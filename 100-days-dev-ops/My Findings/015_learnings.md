# Nautilus Lab: Install Nginx and Configure HTTPS on App Server 3

## 1. Task objective

Prepare **App Server 3 (`stapp03`)** in the Stratos Datacenter for application deployment.

Requirements:
1. Install and configure Nginx on `stapp03`.
2. Deploy the supplied self-signed certificate and private key:
   - `/tmp/nautilus.crt`
   - `/tmp/nautilus.key`
3. Create an Nginx home page containing `Welcome!`.
4. Test HTTPS access from the jump host using the app server hostname.

> Run installation, file, and service commands on `stapp03`, not on the jump host or `stapp01`.

## 2. Connect to App Server 3

From the jump host:

```bash
ssh tony@stapp03
hostname
```

Confirm that the hostname is `stapp03` before making changes. The jump host may not use systemd, so service commands must run on the application server.

## 3. Install Nginx

On `stapp03`:

```bash
sudo dnf install -y nginx
nginx -v
sudo systemctl status nginx --no-pager
```

## 4. Deploy the SSL certificate and key

The task provides a self-signed certificate and key in `/tmp`. A suitable location on RHEL/CentOS-style systems is under `/etc/pki/nginx/`.

```bash
sudo mkdir -p /etc/pki/nginx/certs
sudo mkdir -p /etc/pki/nginx/private

sudo mv /tmp/nautilus.crt /etc/pki/nginx/certs/nautilus.crt
sudo mv /tmp/nautilus.key /etc/pki/nginx/private/nautilus.key

sudo chown root:root /etc/pki/nginx/certs/nautilus.crt
sudo chown root:root /etc/pki/nginx/private/nautilus.key
sudo chmod 644 /etc/pki/nginx/certs/nautilus.crt
sudo chmod 600 /etc/pki/nginx/private/nautilus.key
```

Verify both files exist:

```bash
sudo ls -l /etc/pki/nginx/certs/nautilus.crt
sudo ls -l /etc/pki/nginx/private/nautilus.key
```

The certificate is public information, while the private key should be restricted. Nginx starts as root and can read the root-owned key.

## 5. Configure Nginx for HTTPS

Create a separate server configuration:

```bash
sudo vi /etc/nginx/conf.d/https.conf
```

Press `i` in Vim and enter:

```nginx
server {
    listen 443 ssl;
    server_name _;

    root /usr/share/nginx/html;
    index index.html;

    ssl_certificate /etc/pki/nginx/certs/nautilus.crt;
    ssl_certificate_key /etc/pki/nginx/private/nautilus.key;

    location / {
        try_files $uri $uri/ =404;
    }
}
```

Save and exit: press `Esc`, type `:wq`, then press Enter.

### Important directives

| Directive | Purpose |
|---|---|
| `listen 443 ssl;` | Enables HTTPS on TCP port 443 |
| `server_name _;` | Acts as a catch-all server name |
| `root` | Sets the document root |
| `index index.html;` | Uses `index.html` as the default page |
| `ssl_certificate` | Points to the public certificate |
| `ssl_certificate_key` | Points to the private key |
| `try_files` | Serves an existing file or returns 404 |

## 6. Create the welcome page

The standard Nginx document root on this platform is `/usr/share/nginx/html`.

```bash
echo "Welcome!" | sudo tee /usr/share/nginx/html/index.html
cat /usr/share/nginx/html/index.html
```

Expected output:

```text
Welcome!
```

## 7. Validate and start Nginx

Test the configuration before starting the service:

```bash
sudo nginx -t
```

Expected output includes:

```text
syntax is ok
test is successful
```

If the test succeeds:

```bash
sudo systemctl enable --now nginx
sudo systemctl status nginx --no-pager -l
sudo ss -ltnp | grep ':443'
```

Expected service state: `active (running)`. Port 443 should be listening.

## 8. Test HTTPS from the jump host

Exit `stapp03`:

```bash
exit
```

From the jump host, test the hostname:

```bash
curl -Ik https://stapp03/
```

A successful response should include an HTTP success status, typically:

```text
HTTP/1.1 200 OK
```

Check the page body:

```bash
curl -k https://stapp03/
```

Expected:

```text
Welcome!
```

### Why use `-k`?

The certificate is self-signed, so curl does not trust its certificate chain by default.

- `-I` requests response headers only.
- `-k` allows curl to connect without validating the certificate chain.

`-k` is appropriate for this lab's self-signed certificate test. Production clients should validate certificates from a trusted certificate authority.

## 9. Troubleshooting

### `systemctl` says the system was not booted with systemd

You are likely on the jump host. Connect to `stapp03` and run service commands there:

```bash
ssh tony@stapp03
```

### `Unit nginx.service could not be found`

Check the hostname and package:

```bash
hostname
rpm -q nginx
```

If Nginx is absent, install it on the correct target:

```bash
sudo dnf install -y nginx
```

### `nginx -t` reports a certificate or key error

Check that the files exist and the configured paths match:

```bash
sudo ls -l /etc/pki/nginx/certs/nautilus.crt
sudo ls -l /etc/pki/nginx/private/nautilus.key
sudo grep -R -nE 'ssl_certificate(_key)?|listen 443' /etc/nginx
```

### Nginx cannot bind to port 443

Identify the process using the port:

```bash
sudo ss -ltnp | grep ':443'
```

Do not kill a process until you identify it and confirm it is safe to stop.

### `curl` reports connection refused

On `stapp03`, inspect:

```bash
sudo systemctl status nginx --no-pager -l
sudo nginx -t
sudo ss -ltnp | grep ':443'
sudo journalctl -u nginx -n 50 --no-pager
```

If Nginx is listening but the jump host cannot connect, investigate the lab's network/firewall rules. Do not disable the firewall indiscriminately.

## 10. Final verification checklist

- [ ] Confirmed the target hostname is `stapp03`.
- [ ] Installed Nginx on `stapp03`.
- [ ] Moved the supplied certificate to `/etc/pki/nginx/certs/nautilus.crt`.
- [ ] Moved the supplied private key to `/etc/pki/nginx/private/nautilus.key`.
- [ ] Restricted private-key permissions.
- [ ] Configured Nginx to listen on HTTPS port 443.
- [ ] Configured the supplied certificate and key paths.
- [ ] Created `/usr/share/nginx/html/index.html` containing `Welcome!`.
- [ ] `sudo nginx -t` succeeds.
- [ ] Nginx is enabled and active on `stapp03`.
- [ ] Port 443 is listening.
- [ ] From the jump host, `curl -Ik https://stapp03/` returns a successful HTTP status.
- [ ] From the jump host, `curl -k https://stapp03/` returns `Welcome!`.

**The task is complete only after the HTTPS request from the jump host succeeds using the `stapp03` hostname.**
