# Putting ketro.in online (free, from your laptop)

ketro.in points to the app on your laptop through a **Cloudflare Tunnel**. It's free, and there's no
router setup and no open ports. The site is up while your laptop is on and these three things are running:
the web app (IntelliJ), the ML service, and the tunnel.

## One-time setup

### 1. Add ketro.in to Cloudflare (free)
1. Create a free account at https://dash.cloudflare.com/sign-up.
2. Click **Add a domain**, type `ketro.in` and choose the **Free** plan.
3. Cloudflare shows **two nameservers** (like `xxx.ns.cloudflare.com`). Keep that page open.

### 2. Point GoDaddy to Cloudflare
1. At GoDaddy, open **My Products → ketro.in → DNS → Nameservers → Change Nameservers**.
2. Choose **I'll use my own nameservers** and enter the two Cloudflare nameservers. Save.
3. Back in Cloudflare, click **Check nameservers**. It turns **Active** after anything from a few
   minutes to 24 hours, and Cloudflare emails you. Steps 3-4 below can wait until then.

### 3. Install cloudflared (Command Prompt)
```
winget install --id Cloudflare.cloudflared
```
Then close the Command Prompt and open a new one.

### 4. Create the tunnel (once)
```
cloudflared tunnel login
cloudflared tunnel create ketro
cloudflared tunnel route dns ketro ketro.in
cloudflared tunnel route dns ketro www.ketro.in
```
- `login` opens the browser. Pick **ketro.in** and authorise.
- `create` saves a credentials file in `C:\Users\<you>\.cloudflared\`. Don't share or upload it.

## Every time you want the site online
1. Start the web app in IntelliJ.
2. Double-click **start_ketro.bat** in `K:\sales-inventory-ml`. It opens two windows: the ML service
   and the tunnel.
3. Open https://ketro.in. HTTPS is automatic.

To take the site offline, close the two windows and stop the app.

## Before going online
- **Change the manager password** in `web_app\src\main\resources\application.properties`
  (`selvo.manager.password=...`), then restart the app. The new password applies on every start.
- The database console (`/h2-console`) is now **off**. Turn it on only while offline.
- The 25,000 demo customers all log in with `demo123`, so anyone could log in as one of them and
  spend their fake wallet money. That's fine for a demo. Change `selvo.demo-password` only before the
  first import, because it's set when customers are imported.
