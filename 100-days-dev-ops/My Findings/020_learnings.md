# Nginx + PHP-FPM 8.3 Setup on CentOS Stream 9 (`stapp02`)

This guide covers configuring Nginx on port `8093` with PHP-FPM 8.3 over a Unix socket on App Server 2 (`stapp02`).

## Requirements

* **Host:** `stapp02` (CentOS Stream 9)
* **Nginx:** Listen on port `8093` with document root `/var/www/html`
* **PHP-FPM:** Version `8.3` listening on Unix socket `/var/run/php-fpm/default.sock`
* **Application Files:** Do not modify existing `/var/www/html/index.php` or `/var/www/html/info.php`
* **Verification:** `curl http://stapp02:8093/index.php` prints `Welcome to xFusionCorp Industries!` and `info.php` reports PHP `8.3`

## Step-by-Step Commands

### 1. Connect to `stapp02` and Install Nginx & PHP-FPM 8.3

```bash
ssh steve@stapp02
sudo dnf module list php
```

If `php:8.3` is available in AppStream:

```bash
sudo dnf module reset php -y
sudo dnf module enable php:8.3 -y
sudo dnf install -y nginx php-fpm php-cli
```

If `php:8.3` requires Remi on CentOS Stream 9:

```bash
sudo dnf install -y epel-release
sudo dnf install -y https://rpms.remirepo.net/enterprise/remi-release-9.rpm
sudo dnf module reset php -y
sudo dnf module enable php:remi-8.3 -y
sudo dnf install -y nginx php-fpm php-cli
```

Verify installed versions:

```bash
php -v
nginx -v
```

### 2. Create the PHP-FPM Socket Directory (`/var/run/php-fpm`)

```bash
sudo mkdir -p /var/run/php-fpm
sudo chown nginx:nginx /var/run/php-fpm
echo "d /run/php-fpm 0755 nginx nginx -" | sudo tee /etc/tmpfiles.d/php-fpm.conf
```

### 3. Configure PHP-FPM Pool (`/etc/php-fpm.d/www.conf`)

Set PHP-FPM to run as `nginx` and listen on `/var/run/php-fpm/default.sock`:

```bash
sudo cp /etc/php-fpm.d/www.conf /etc/php-fpm.d/www.conf.bak
sudo sed -i 's|^user = .*|user = nginx|' /etc/php-fpm.d/www.conf
sudo sed -i 's|^group = .*|group = nginx|' /etc/php-fpm.d/www.conf
sudo sed -i 's|^listen = .*|listen = /var/run/php-fpm/default.sock|' /etc/php-fpm.d/www.conf
sudo sed -i 's|^;listen.owner = .*|listen.owner = nginx|' /etc/php-fpm.d/www.conf
sudo sed -i 's|^;listen.group = .*|listen.group = nginx|' /etc/php-fpm.d/www.conf
sudo sed -i 's|^;listen.mode = .*|listen.mode = 0660|' /etc/php-fpm.d/www.conf
```

### 4. Configure Nginx (`/etc/nginx/nginx.conf`)

```bash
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

    server {
        listen       8093;
        listen       [::]:8093;
        server_name  _;
        root         /var/www/html;
        index        index.php index.html index.htm;

        location / {
            try_files $uri $uri/ =404;
        }

        location ~ \.php$ {
            try_files $uri =404;
            fastcgi_pass unix:/var/run/php-fpm/default.sock;
            fastcgi_index index.php;
            fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
            include fastcgi_params;
        }
    }
}
EOF

sudo chown -R nginx:nginx /var/www/html
```

### 5. Validate Syntax, Start Services, and Verify

```bash
sudo php-fpm -t && sudo nginx -t
sudo systemctl enable --now php-fpm nginx
ls -la /var/run/php-fpm/default.sock
```

From `jump_host`:

```bash
curl http://stapp02:8093/index.php
curl -s http://stapp02:8093/info.php | grep -i "PHP Version"
```

## Key Takeaways

* **Aligning Nginx and PHP-FPM users:** On RHEL/CentOS Stream, `php-fpm` defaults to `user = apache` and `group = apache`. Updating `user`, `group`, `listen.owner`, and `listen.group` to `nginx` prevents `502 Bad Gateway` / `Permission denied` errors when Nginx connects to the Unix socket.
* **Persisting `/run` directories:** `/var/run` (`/run`) is mounted on `tmpfs` and cleared on reboot. Adding an `/etc/tmpfiles.d/php-fpm.conf` entry ensures `/run/php-fpm` is recreated automatically at boot.
* **`SCRIPT_FILENAME` in FastCGI:** Passing `fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;` alongside `include fastcgi_params;` tells PHP-FPM the exact file path to execute so it renders PHP output rather than returning a blank page or downloading raw source code.