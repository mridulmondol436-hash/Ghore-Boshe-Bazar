ঘরে বসে বাজার — আপডেটেড Deploy ও Android App Source

এই প্যাকেজে:
- Flask ওয়েবসাইটের কোড
- SVG লোগো (ওয়েবসাইট Header ও favicon)
- /download APK download page এবং route
- Android WebView app-এর Android Studio source project
- Render Blueprint ও requirements

গুরুত্বপূর্ণ সীমাবদ্ধতা:
1. এই ZIP হলো আপনার আপলোড করা Online_Deploy_Package-এর সংশোধিত সংস্করণ; এটি আপনার ফোনে থাকা ghore_boshe_bazar_v2-এর সম্পূর্ণ মূল ZIP নয়। সরাসরি পুরোনো প্রজেক্টের উপর overwrite করবেন না।
2. APK binary এখনো তৈরি হয়নি। Android source project আছে। Android Studio-তে খুলে MainActivity.java-তে WEBSITE_URL-এ Render-এর আসল URL বসিয়ে Build > Build APK(s) করতে হবে।
3. APK প্রকাশের পর GitHub Release-এ APK আপলোড করে Render-এর APK_DOWNLOAD_URL environment variable-এ public APK URL দিতে হবে। তারপর Render redeploy করলে /download পেজের বাটন কাজ করবে।
4. Render free filesystem স্থায়ী নয়; SQLite অর্ডার/চ্যাট ডেটা হারাতে পারে। বাস্তব ব্যবহারের আগে persistent/managed database configure করুন। Render-এ persistent disk সাধারণত paid service প্রয়োজন করে।
5. Render-এ ADMIN_PASSWORD অবশ্যই শক্তিশালী নিজস্ব পাসওয়ার্ড দিন; SECRET_KEY generate করুন। Default password ব্যবহার করবেন না।

Termux-এ আলাদা ফোল্ডারে পরীক্ষা:
  cd ~
  unzip Ghore_Boshe_Bazar_Online_Deploy_FIXED.zip
  cd Ghore_Boshe_Bazar_Online_Deploy
  pkg update -y
  pkg install python -y
  pip install -r requirements.txt
  ADMIN_USER=admin ADMIN_PASSWORD='নিজের-শক্তিশালী-পাসওয়ার্ড' SECRET_KEY='একটি-দীর্ঘ-এলোমেলো-সিক্রেট' python app.py

তারপর ফোনের browser-এ http://127.0.0.1:5000 খুলুন।
APK পেজ: http://127.0.0.1:5000/download

Render:
- GitHub-এ এই প্যাকেজের project folder-এর ফাইল upload করুন।
- Render > New > Blueprint > repository নির্বাচন করুন।
- ADMIN_PASSWORD সেট করুন।
- Deploy শেষ হলে Render URL কপি করুন।
- Android app-এর MainActivity.java-তে WEBSITE_URL-এ Render URL বসিয়ে APK build করুন।
- APK release URL Render-এর APK_DOWNLOAD_URL-এ সেট করে redeploy করুন।

Termux-এ চালু থাকা local Flask server ফোন বন্ধ/Termux বন্ধ/নেটওয়ার্ক বদলালে বন্ধ হতে পারে। সবার জন্য ২৪/৭ online রাখতে cloud hosting প্রয়োজন।
