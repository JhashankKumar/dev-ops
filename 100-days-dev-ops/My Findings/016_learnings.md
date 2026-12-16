# Configuring an Nginx HTTP Load Balancer in Stratos DC

## Scenario & Objective

To resolve website performance degradation caused by increasing traffic, the Nautilus production support team migrated the web application onto a high-availability stack in **Stratos DC**. The final step is configuring the Load Balancer server (`stlb01`) with **Nginx** to distribute incoming HTTP traffic across all three application servers (`stapp01`, `stapp02`, and `stapp03`) running Apache (`httpd`).

### Key Requirements

* **LBR Server (`stlb01`):** Install and configure Nginx.

* **Single Configuration File:** Define load balancing strictly inside the `http` context of `/etc/nginx/nginx.conf`.

* **Backend App Servers (`stapp01`, `stapp02`, `stapp03`):** Do not change the existing Apache listening port (`8087`), and ensure the `httpd` service is active and enabled on all three nodes.

* **Verification:** Confirm the application is reachable through `curl http://stlb01:80`.

---

## Step-by-Step Implementation

### 1. Verify Apache (`httpd`) on All App Servers

On `stapp01`, `stapp02`, and `stapp03`, confirm the listening port (`8087`) without modifying `/etc/httpd/conf/httpd.conf` and ensure `httpd` is running:

```
grep -E "^Listen" /etc/httpd/conf/httpd.conf
sudo systemctl enable --now httpd
sudo systemctl is-active httpd



```

Expected output on each app server: `Listen 8087` and `active`.

---

### 2. Install Nginx on the Load Balancer (`stlb01`)

Connect to `stlb01` and install Nginx:

```
ssh loki@stlb01
sudo yum install -y nginx
nginx -v



```

---

### 3. Configure `/etc/nginx/nginx.conf`

Back up the default configuration file and configure a single `http` context containing an `upstream` pool for the three app servers on port `8087` and a `server` block proxying port `80` traffic to that upstream:

```
sudo cp /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak

sudo tee /etc/nginx/nginx.conf > /dev/null <<'EOF'
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log notice;
pid /run/nginx.pid;

events {
    worker_connections 1024;
}

http {
    log_format  main  '$remote_addr - $remote_user [$time_local] "$request" '
                      '$status $body_bytes_sent "$http_referer" '
                      '"$http_user_agent" "$http_x_forwarded_for"';

    access_log  /var/log/nginx/access.log  main;

    sendfile            on;
    tcp_nopush          on;
    keepalive_timeout   65;
    types_hash_max_size 4096;

    include             /etc/nginx/mime.types;
    default_type        application/octet-stream;

    upstream app_servers {
        server stapp01:8087;
        server stapp02:8087;
        server stapp03:8087;
    }

    server {
        listen       80;
        listen       [::]:80;
        server_name  _;

        location / {
            proxy_pass http://app_servers;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        }
    }
}
EOF



```

---

### 4. Validate Syntax and Start Nginx

Always validate Nginx syntax with `nginx -t` before starting or reloading the service:

```
sudo nginx -t && sudo systemctl enable --now nginx



```

Expected output:
* `nginx: the configuration file /etc/nginx/nginx.conf syntax is ok`
* `nginx: configuration file /etc/nginx/nginx.conf test is successful`

---

### 5. Verify Load Balancing

Send multiple HTTP requests to `stlb01:80` to verify HTTP `200 OK` responses and round-robin distribution across `stapp01`, `stapp02`, and `stapp03`:

```
curl -i http://stlb01:80



```

---

## Troubleshooting & Key Takeaways

* **Single `http` Block Rule:** Nginx allows only **one** top-level `http { ... }` block. Pasting a full snippet containing `http { ... }` into an existing `/etc/nginx/nginx.conf` triggers:
  * `"http" directive is duplicate` (if placed below the existing `http` block), or
  * `"http" directive is not allowed here` (if nested inside `http` or `server`).
* **Always Back Up Before Editing:** Creating `/etc/nginx/nginx.conf.bak` makes recovery instantaneous if manual edits introduce brace mismatches.
* **`vi` Save & Exit Workflow:** Press `Esc` to return to Command mode, then type `:wq` and press `Enter` to save and exit (or `:q!` to discard changes).
* **Test Before Reloading:** `systemctl reload nginx` fails if Nginx is not yet running or if syntax errors exist. Combining `sudo nginx -t && sudo systemctl enable --now nginx` ensures the config is valid before starting the daemon.
* **Preserve Forwarded Client Headers:** Passing `Host`, `X-Real-IP`, and `X-Forwarded-For` inside `location /` ensures backend Apache servers see the original request host and client IP rather than only the load balancer's IP.