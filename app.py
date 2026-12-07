import os, sqlite3, secrets
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_socketio import SocketIO, join_room, emit

BASE=os.path.dirname(os.path.abspath(__file__))
DB_PATH=os.environ.get("DATABASE_PATH",os.path.join(BASE,"bazar.db"))
os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)),exist_ok=True)
ADMIN_USER=os.environ.get("ADMIN_USER","admin")
ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD","ChangeMe123!")
app=Flask(__name__); app.secret_key=os.environ.get("SECRET_KEY",secrets.token_hex(32))
socketio=SocketIO(app,cors_allowed_origins="*",async_mode="threading")

AREAS=["রাজশাহী উপশহর","রাজশাহী কোর্ট স্টেশন","রাজশাহী পদ্মা আবাসিক","রাজশাহী লক্ষীপুর","রাজশাহী সাহেব বাজার","রাজশাহী রানিবাজার","বহরমপুর","তালাইমারি","বিনোদপুর","কাটাখালি","পবা","রাজশাহীর অন্যান্য এলাকা"]
DELIVERY_FEES={"রাজশাহী উপশহর":50,"রাজশাহী কোর্ট স্টেশন":60,"রাজশাহী পদ্মা আবাসিক":60,"রাজশাহী লক্ষীপুর":50,"রাজশাহী সাহেব বাজার":40,"রাজশাহী রানিবাজার":45,"বহরমপুর":60,"তালাইমারি":50,"বিনোদপুর":70,"কাটাখালি":100,"পবা":100,"রাজশাহীর অন্যান্য এলাকা":70}
STATUSES=["নতুন অর্ডার","ক্রেতার সাথে কথা হচ্ছে","দাম নিশ্চিত","বাজার সংগ্রহ চলছে","রাইডার বের হয়েছে","ডেলিভারি সম্পন্ন","বাতিল"]

def connect():
    c=sqlite3.connect(DB_PATH,timeout=20); c.row_factory=sqlite3.Row; return c
def init_db():
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,token TEXT UNIQUE NOT NULL,customer TEXT NOT NULL,phone TEXT NOT NULL,area TEXT NOT NULL,address TEXT NOT NULL,items TEXT NOT NULL,requested_time TEXT NOT NULL,notes TEXT,fee INTEGER NOT NULL,status TEXT NOT NULL,lat REAL,lng REAL,location_text TEXT,created TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id INTEGER NOT NULL,sender TEXT NOT NULL,message TEXT NOT NULL,created TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS guest_chats(id INTEGER PRIMARY KEY AUTOINCREMENT,token TEXT UNIQUE NOT NULL,name TEXT NOT NULL,phone TEXT NOT NULL,created TEXT NOT NULL,last_message TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS guest_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER NOT NULL,sender TEXT NOT NULL,message TEXT NOT NULL,created TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS staff_logins(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT NOT NULL,created TEXT NOT NULL,ip TEXT)""")
init_db()  # Ensure tables exist when started by Gunicorn/Render

def get_order(oid):
    with connect() as c:return c.execute("SELECT * FROM orders WHERE id=?",(oid,)).fetchone()
def messages_for(oid):
    with connect() as c:return c.execute("SELECT * FROM messages WHERE order_id=? ORDER BY id",(oid,)).fetchall()
def add_message(oid,sender,message):
    stamp=datetime.now().strftime("%d-%m-%Y %H:%M:%S")
    with connect() as c:c.execute("INSERT INTO messages(order_id,sender,message,created) VALUES(?,?,?,?)",(oid,sender,message,stamp))
    return {"order_id":oid,"sender":sender,"message":message,"created":stamp}
def admin_required(f):
    @wraps(f)
    def inner(*a,**kw):
        if not session.get("admin"):return redirect(url_for("admin_login"))
        return f(*a,**kw)
    return inner

@app.route("/")
def home():return render_template("home.html",areas=AREAS,fees=DELIVERY_FEES)
@app.post("/place-order")
def place_order():
    d={k:request.form.get(k,"").strip() for k in ["customer","phone","area","address","items","requested_time","notes","location_text"]}
    if not all(d[k] for k in ["customer","phone","area","address","items"]):flash("নাম, ফোন, এলাকা, ঠিকানা ও বাজারের তালিকা পূরণ করুন।");return redirect("/")
    if d["area"] not in AREAS:flash("রাজশাহীর তালিকাভুক্ত এলাকা নির্বাচন করুন।");return redirect("/")
    token=secrets.token_urlsafe(20); fee=DELIVERY_FEES.get(d["area"],70)
    with connect() as c:
        cur=c.execute("""INSERT INTO orders(token,customer,phone,area,address,items,requested_time,notes,fee,status,location_text,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (token,d["customer"],d["phone"],d["area"],d["address"],d["items"],d["requested_time"] or "সময় নিশ্চিত করে জানাব",d["notes"],fee,STATUSES[0],d["location_text"],datetime.now().strftime("%d-%m-%Y %H:%M:%S")))
        oid=cur.lastrowid
    add_message(oid,"সিস্টেম","অর্ডার এসেছে। অ্যাডমিন বাজারের দাম ও ডেলিভারি সময় নিশ্চিত করবেন।")
    socketio.emit("new_order",{"order_id":oid,"customer":d["customer"],"area":d["area"]},room="admin_all")
    return redirect(url_for("customer_order",token=token))
@app.route("/order/<token>")
def customer_order(token):
    with connect() as c:order=c.execute("SELECT * FROM orders WHERE token=?",(token,)).fetchone()
    if not order:return "অর্ডার পাওয়া যায়নি",404
    return render_template("customer.html",order=order,messages=messages_for(order["id"]),token=token)
@app.post("/customer-location/<token>")
def customer_location(token):
    d=request.get_json(silent=True) or {}
    with connect() as c:order=c.execute("SELECT id FROM orders WHERE token=?",(token,)).fetchone()
    if not order:return jsonify(ok=False),404
    with connect() as c:c.execute("UPDATE orders SET lat=?,lng=?,location_text=? WHERE id=?",(d.get("lat"),d.get("lng"),d.get("text",""),order["id"]))
    data={"order_id":order["id"],"lat":d.get("lat"),"lng":d.get("lng"),"text":d.get("text","")}
    socketio.emit("location_update",data,room=f"order_{order['id']}");socketio.emit("location_update",data,room="admin_all")
    return jsonify(ok=True)


@app.route("/live-chat",methods=["GET","POST"])
def live_chat():
    if request.method=="POST":
        name=request.form.get("name","").strip()[:100]
        phone=request.form.get("phone","").strip()[:30]
        if not name or not phone:
            flash("নাম ও ফোন নম্বর দিন।");return redirect("/live-chat")
        token=secrets.token_urlsafe(24);stamp=datetime.now().strftime("%d-%m-%Y %H:%M:%S")
        with connect() as c:
            cur=c.execute("INSERT INTO guest_chats(token,name,phone,created,last_message) VALUES(?,?,?,?,?)",(token,name,phone,stamp,stamp))
            cid=cur.lastrowid
        add_guest_message(cid,"সিস্টেম","স্বাগতম! বাজারের তালিকা, দাম বা ডেলিভারি নিয়ে এখানে কথা বলুন।")
        socketio.emit("new_guest_chat",{"chat_id":cid,"name":name,"phone":phone},room="admin_all")
        return redirect(url_for("guest_chat",token=token))
    return render_template("live_chat_start.html")
@app.route("/live-chat/<token>")
def guest_chat(token):
    with connect() as c:chat=c.execute("SELECT * FROM guest_chats WHERE token=?",(token,)).fetchone()
    if not chat:return "চ্যাট পাওয়া যায়নি",404
    with connect() as c:msgs=c.execute("SELECT * FROM guest_messages WHERE chat_id=? ORDER BY id",(chat["id"],)).fetchall()
    return render_template("guest_chat.html",chat=chat,messages=msgs,token=token)
def add_guest_message(cid,sender,message):
    stamp=datetime.now().strftime("%d-%m-%Y %H:%M:%S")
    with connect() as c:
        c.execute("INSERT INTO guest_messages(chat_id,sender,message,created) VALUES(?,?,?,?)",(cid,sender,message,stamp))
        c.execute("UPDATE guest_chats SET last_message=? WHERE id=?",(stamp,cid))
    return {"chat_id":cid,"sender":sender,"message":message,"created":stamp}

@app.route("/download")
def download():
    apk_url=os.environ.get("APK_DOWNLOAD_URL","").strip()
    return render_template("download.html", apk_url=apk_url or None)

@app.route("/admin/login",methods=["GET","POST"])
def admin_login():
    if request.method=="POST":
        if request.form.get("username","").strip()==ADMIN_USER and secrets.compare_digest(request.form.get("password",""),ADMIN_PASSWORD):
            session["admin"]=True;session["admin_name"]=request.form.get("staff_name","").strip() or ADMIN_USER
            with connect() as c:c.execute("INSERT INTO staff_logins(username,created,ip) VALUES(?,?,?)",(session["admin_name"],datetime.now().strftime("%d-%m-%Y %H:%M:%S"),request.remote_addr))
            return redirect("/admin")
        flash("লগইন ভুল হয়েছে।")
    return render_template("login.html")
@app.route("/admin")
@admin_required
def admin():
    with connect() as c:orders=c.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    data=[]
    for o in orders:
        d=dict(o);d["messages"]=[dict(m) for m in messages_for(o["id"])];data.append(d)
    with connect() as c:guests=c.execute("SELECT * FROM guest_chats ORDER BY id DESC").fetchall()
    guest_data=[]
    for g in guests:
        d=dict(g);d["messages"]=[dict(m) for m in (connect().execute("SELECT * FROM guest_messages WHERE chat_id=? ORDER BY id",(g["id"],)).fetchall())];guest_data.append(d)
    return render_template("admin.html",orders=data,guest_chats=guest_data,statuses=STATUSES,areas=AREAS,staff=session.get("admin_name"))
@app.post("/admin/status")
@admin_required
def update_status():
    oid=request.form.get("order_id");status=request.form.get("status")
    if status not in STATUSES:return "ভুল স্ট্যাটাস",400
    with connect() as c:c.execute("UPDATE orders SET status=? WHERE id=?",(status,oid))
    socketio.emit("status_update",{"order_id":int(oid),"status":status},room=f"order_{oid}")
    flash(f"অর্ডার #{oid} আপডেট হয়েছে।");return redirect("/admin")
@app.route("/admin/logout")
def admin_logout():session.clear();return redirect("/admin/login")
@socketio.on("join_order")
def on_join_order(data):
    oid=int(data.get("order_id",0));token=data.get("token","");order=get_order(oid)
    if order and (session.get("admin") or secrets.compare_digest(order["token"],token)):
        join_room(f"order_{oid}")
        if session.get("admin"):join_room("admin_all")
        emit("joined",{"ok":True,"order_id":oid})

@socketio.on("join_guest")
def on_join_guest(data):
    cid=int(data.get("chat_id",0));token=data.get("token","")
    with connect() as c:chat=c.execute("SELECT * FROM guest_chats WHERE id=?",(cid,)).fetchone()
    if chat and (session.get("admin") or secrets.compare_digest(chat["token"],token)):
        join_room(f"guest_{cid}")
        if session.get("admin"):join_room("admin_all")
        emit("joined_guest",{"ok":True,"chat_id":cid})
@socketio.on("guest_chat_message")
def on_guest_chat(data):
    cid=int(data.get("chat_id",0));msg=str(data.get("message","")).strip()[:2000];token=data.get("token","")
    with connect() as c:chat=c.execute("SELECT * FROM guest_chats WHERE id=?",(cid,)).fetchone()
    if not chat or not msg or (not session.get("admin") and not secrets.compare_digest(chat["token"],token)):return
    sender=("অ্যাডমিন • "+(session.get("admin_name") or ADMIN_USER)) if session.get("admin") else chat["name"]
    socketio.emit("guest_new_message",add_guest_message(cid,sender,msg),room=f"guest_{cid}")

@socketio.on("chat_message")
def on_chat(data):
    oid=int(data.get("order_id",0));msg=str(data.get("message","")).strip()[:2000];token=data.get("token","");order=get_order(oid)
    if not order or not msg:return
    if not session.get("admin") and not secrets.compare_digest(order["token"],token):return
    sender=("অ্যাডমিন • "+(session.get("admin_name") or ADMIN_USER)) if session.get("admin") else "ক্রেতা"
    socketio.emit("new_message",add_message(oid,sender,msg),room=f"order_{oid}")
if __name__=="__main__":
    init_db();print("ঘরে বসে বাজার চালু: http://127.0.0.1:5000")
    socketio.run(app,host="0.0.0.0",port=5000,allow_unsafe_werkzeug=True)
