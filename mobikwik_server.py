import base64
import http.server
import json
import os  # Render के पोर्ट के लिए जरूरी
import re
import socketserver
import time
import urllib.parse
import requests
from Crypto.Cipher import PKCS1_v1_5
from Crypto.PublicKey import RSA

# Render द्वारा दिए गए पोर्ट को ऑटोमैटिक पिक करेगा, लोकल पर 8080 रहेगा
PORT = int(os.environ.get("PORT", 8080))
PUBLIC_KEY_PEM = None
LAST_GENERATE_TIME_ID = ""  # ओटीपी रिक्वेस्ट की आईडी स्टोर करने के लिए


def fetch_public_key():
  """मोबिक्विक की वेबसाइट से ऑटोमैटिक पब्लिक की फेच करेगा"""
  try:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            " (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    res = requests.get("https://www.mobikwik.com/", headers=headers, timeout=10)
    script_urls = re.findall(
        r'src="(https://static\.mobikwik\.com[^"]+\.js)"', res.text
    )
    for s in re.findall(r'src="(\./[^"]+\.js)"', res.text):
      script_urls.append(f"https://www.mobikwik.com/{s.lstrip('./')}")

    for url in script_urls:
      try:
        js_res = requests.get(url, headers=headers, timeout=5)
        match = re.search(
            r"(MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ[A-Za-z0-9+/=]+)", js_res.text
        )
        if match:
          b64_key = match.group(1)
          formatted_key = "-----BEGIN PUBLIC KEY-----\n"
          for i in range(0, len(b64_key), 64):
            formatted_key += b64_key[i : i + 64] + "\n"
          formatted_key += "-----END PUBLIC KEY-----"
          return formatted_key
      except:
        continue
  except:
    pass
  return None


class MyHandler(http.server.SimpleHTTPRequestHandler):

  def do_GET(self):
    global LAST_GENERATE_TIME_ID

    if self.path == "/":
      self.send_response(200)
      self.send_header("Content-type", "text/html; charset=utf-8")
      self.end_headers()

      html_content = """
            <!DOCTYPE html>
            <html lang="hi">
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
                <title>MobiKwik OTP & Dashboard</title>
                <style>
                    body { font-family: Roboto, sans-serif; background: #f5f6f8; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }
                    .card { background: #ffffff; padding: 25px; border-radius: 16px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); width: 100%; max-width: 450px; text-align: center; }
                    h2 { color: #0047FF; margin-bottom: 15px; }
                    input { width: 100%; padding: 12px; margin-bottom: 12px; border: 1px solid #E7EAF0; border-radius: 8px; font-size: 16px; box-sizing: border-box; }
                    button { background: #0047FF; color: white; border: none; padding: 12px; width: 100%; border-radius: 8px; font-size: 16px; cursor: pointer; font-weight: 600; }
                    button:hover { background: #0028B5; }
                    .hidden { display: none; }
                    #responseBox, #dashboardBox { margin-top: 15px; font-size: 14px; text-align: left; background: #F5F6F8; padding: 12px; border-radius: 8px; word-break: break-all; }
                    .info-row { margin-bottom: 8px; }
                </style>
            </head>
            <body>
            <div class="card">
                <h2>MobiKwik Portal</h2>
                
                <!-- Step 1: Send OTP -->
                <div id="step1">
                    <input type="text" id="mobileInput" placeholder="10 अंकों का मोबाइल नंबर दर्ज करें" maxlength="10">
                    <button onclick="sendOtp()">OTP भेजें</button>
                </div>

                <!-- Step 2: Verify OTP -->
                <div id="step2" class="hidden">
                    <p id="otpMsg" style="color: #666; font-size: 13px; margin-bottom: 10px;"></p>
                    <input type="text" id="otpInput" placeholder="6 अंकों का OTP दर्ज करें" maxlength="6">
                    <button onclick="verifyOtp()">OTP वेरीफाई करें</button>
                </div>

                <div id="responseBox" class="hidden"></div>

                <!-- Dashboard (UPI & Profile Info) -->
                <div id="dashboardBox" class="hidden">
                    <h3 style="color: #0047FF; margin-top:0;">यूजर प्रोफाइल और यूपीआई</h3>
                    <div class="info-row"><b>नाम:</b> <span id="userName">-</span></div>
                    <div class="info-row"><b>मोबाइल:</b> <span id="userContact">-</span></div>
                    <div class="info-row"><b>यूपीआई आईडी (VPA):</b> <span id="userVpa">-</span></div>
                    <div class="info-row"><b>वॉलेट बैलेंस:</b> ₹<span id="userBalance">0.0</span></div>
                    <div class="info-row"><b>KYC स्टेटस:</b> <span id="userKyc">-</span></div>
                </div>
            </div>

            <script>
                let currentMobile = "";

                async function sendOtp() {
                    currentMobile = document.getElementById('mobileInput').value.trim();
                    const resBox = document.getElementById('responseBox');
                    if (currentMobile.length !== 10) { alert("कृपया सही नंबर दर्ज करें!"); return; }
                    
                    resBox.style.display = "block";
                    resBox.innerHTML = "ओटीपी भेजा जा रहा है...";
                    
                    const res = await fetch('/send-otp?mobile=' + currentMobile);
                    const data = await res.json();
                    
                    if(data.status === 200 && data.response.success) {
                        document.getElementById('step1').classList.add('hidden');
                        document.getElementById('step2').classList.remove('hidden');
                        document.getElementById('otpMsg').innerText = "ओटीपी आपके नंबर " + currentMobile + " पर भेज दिया गया है।";
                        resBox.style.display = "none";
                    } else {
                        resBox.innerHTML = "<b>एरर:</b> " + JSON.stringify(data.response);
                    }
                }

                async function verifyOtp() {
                    const otp = document.getElementById('otpInput').value.trim();
                    const resBox = document.getElementById('responseBox');
                    if (otp.length !== 6) { alert("कृपया 6 अंकों का सही ओटीपी दर्ज करें!"); return; }

                    resBox.style.display = "block";
                    resBox.innerHTML = "ओटीपी वेरीफाई हो रहा है...";

                    const res = await fetch(`/verify-otp?mobile=${currentMobile}&otp=${otp}`);
                    const data = await res.json();

                    if(data.status === 200 && data.response.success) {
                        resBox.style.display = "none";
                        document.getElementById('step2').classList.add('hidden');
                        
                        // डैशबोर्ड डेटा दिखाना
                        const loginRes = data.response.data.loginResponse;
                        const upiRes = data.response.data.upiResponse;

                        document.getElementById('userName').innerText = loginRes.name || "उपलब्ध नहीं";
                        document.getElementById('userContact').innerText = loginRes.contactNo;
                        document.getElementById('userVpa').innerText = upiRes.vpa || "लिंक नहीं है";
                        document.getElementById('userBalance').innerText = loginRes.balance;
                        document.getElementById('userKyc').innerText = loginRes.kycStatus === 0 ? "Non-KYC / Basic" : "Verified";

                        document.getElementById('dashboardBox').classList.remove('hidden');

                        // चिप्ससेलर ऐप के पैरेंट विंडो को सिर्फ मोबाइल और यूपीआई भेजें (iframe ब्रिज)
                        if (window.parent && window.parent !== window) {
                            try {
                                window.parent.postMessage({
                                    type: "MOBIKWIK_VERIFIED",
                                    vpa: upiRes.vpa || "",
                                    contactNo: loginRes.contactNo || ""
                                }, "*");
                            } catch (e) {
                                console.log("postMessage फेल:", e);
                            }
                        }
                    } else {
                        resBox.innerHTML = "<b>वेरिफिकेशन फेल:</b> " + JSON.stringify(data.response);
                    }
                }
            </script>
            </body>
            </html>
            """
      self.wfile.write(html_content.encode("utf-8"))

    elif self.path.startswith("/send-otp"):
      query_components = urllib.parse.parse_qs(
          urllib.parse.urlparse(self.path).query
      )
      mobile = query_components.get("mobile", [""])[0]

      if len(mobile) == 10 and PUBLIC_KEY_PEM:
        url = "https://webapi.mobikwik.com/p/otp/v1/generate"
        payload_data = {
            "cell": str(mobile),
            "module": "LOGIN",
            "otpTime": int(time.time() * 1000),
        }
        try:
          json_str = json.dumps(payload_data)
          key = RSA.import_key(PUBLIC_KEY_PEM)
          cipher = PKCS1_v1_5.new(key)
          encrypted_bytes = cipher.encrypt(json_str.encode("utf-8"))
          encrypted_base64 = base64.b64encode(encrypted_bytes).decode("utf-8")

          final_payload = {"data": encrypted_base64}
          headers = {
              "Content-Type": "application/json",
              "X-MClient": "0",
              "Origin": "https://www.mobikwik.com",
              "Referer": "https://www.mobikwik.com/",
          }
          response = requests.post(url, headers=headers, json=final_payload)
          resp_json = response.json()

          # यहाँ से generateOtpRequestTimeId सुरक्षित रख लेते हैं ताकि verify के वक्त काम आए
          if resp_json.get("success"):
            global LAST_GENERATE_TIME_ID
            LAST_GENERATE_TIME_ID = resp_json.get("data", {}).get(
                "requestProcessTimeId", ""
            )

          result_data = {"status": response.status_code, "response": resp_json}
        except Exception as e:
          result_data = {"status": 500, "response": str(e)}
      else:
        result_data = {"status": 400, "response": "Invalid number or key missing"}

      self.send_response(200)
      self.send_header("Content-type", "application/json")
      self.send_header("Access-Control-Allow-Origin", "*")
      self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
      self.send_header("Access-Control-Allow-Headers", "Content-Type")
      self.end_headers()
      self.wfile.write(json.dumps(result_data).encode("utf-8"))

    elif self.path.startswith("/verify-otp"):
      query_components = urllib.parse.parse_qs(
          urllib.parse.urlparse(self.path).query
      )
      mobile = query_components.get("mobile", [""])[0]
      otp = query_components.get("otp", [""])[0]

      verify_url = "https://webapi.mobikwik.com/p/account/onboard/verify/v3"
      verify_payload = {
          "v": "3",
          "cell": str(mobile),
          "otp": str(otp),
          "generateOtpRequestTimeId": LAST_GENERATE_TIME_ID,
          "module": "LOGIN",
          "otpTime": int(time.time() * 1000),
      }
      verify_headers = {
          "Content-Type": "application/json",
          "X-MClient": "0",
          "Origin": "https://www.mobikwik.com",
          "Referer": "https://www.mobikwik.com/",
      }

      try:
        v_response = requests.post(
            verify_url, headers=verify_headers, json=verify_payload
        )
        result_data = {
            "status": v_response.status_code,
            "response": v_response.json(),
        }
      except Exception as e:
        result_data = {"status": 500, "response": str(e)}

      self.send_response(200)
      self.send_header("Content-type", "application/json")
      self.send_header("Access-Control-Allow-Origin", "*")
      self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
      self.send_header("Access-Control-Allow-Headers", "Content-Type")
      self.end_headers()
      self.wfile.write(json.dumps(result_data).encode("utf-8"))


if __name__ == "__main__":
  print("मोबिक्विक से पब्लिक की ऑटो-फेच की जा रही है...")
  PUBLIC_KEY_PEM = fetch_public_key()
  if not PUBLIC_KEY_PEM:
    print("की नहीं मिल पाई, कृपया इंटरनेट चेक करें।")
  else:
    print(f"लोकल सर्वर शुरू हो गया है: http://localhost:{PORT}")
    print("ब्राउज़र में इस लिंक को खोलें और ओटीपी भेजें व वेरीफाई करें।")
    # बाइंडिंग 0.0.0.0 ताकि Render इसे पब्लिकली एक्सेस दे सके
    with socketserver.TCPServer(("0.0.0.0", PORT), MyHandler) as httpd:
      httpd.serve_forever()
