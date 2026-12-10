# Deploy Java Application on Tomcat – App Server 1

## Task Requirements

The Nautilus application development team requires deployment of a Java-based application using Apache Tomcat.

- Install Tomcat on App Server 1 (`stapp01`).
- Configure Tomcat to listen on port `6200`.
- Deploy `ROOT.war` from the Jump host (`/tmp`).
- Ensure the application is accessible directly through the base URL:

```bash
curl http://stapp01:6200
```

---

## 1. Connect to App Server 1

From the Jump host:

```bash
ssh tony@stapp01
```

Verify the server:

```bash
hostname
```

Expected output:

```text
stapp01
```

## 2. Install Tomcat

Install Tomcat using the package manager:

```bash
sudo yum install tomcat -y
```

Verify installation:

```bash
rpm -qa | grep tomcat
```

## 3. Configure Tomcat Port

Open the Tomcat configuration file:

```bash
sudo vi /etc/tomcat/server.xml
```

Find the HTTP Connector configuration:

```xml
<Connector port="8080" protocol="HTTP/1.1"
```

Change the port from `8080` to `6200`:

```xml
<Connector port="6200" protocol="HTTP/1.1"
```

### Alternative: Update Using sed

Instead of manually editing the file, use:

```bash
sudo sed -i 's/port="8080"/port="6200"/' /etc/tomcat/server.xml
```

Verify the configuration:

```bash
grep 'Connector port=' /etc/tomcat/server.xml
```

## 4. Enable and Restart Tomcat

Reload systemd configuration:

```bash
sudo systemctl daemon-reload
```

Enable Tomcat at system startup:

```bash
sudo systemctl enable tomcat
```

Restart Tomcat:

```bash
sudo systemctl restart tomcat
```

Check service status:

```bash
sudo systemctl status tomcat --no-pager
```

Expected status:

```text
Active: active (running)
```

## 5. Transfer ROOT.war from Jump Host

Exit App Server 1:

```bash
exit
```

On the Jump host, verify that the WAR file exists:

```bash
ls -lh /tmp/ROOT.war
```

Copy the WAR file to App Server 1:

```bash
scp /tmp/ROOT.war tony@stapp01:/tmp/ROOT.war
```

## 6. Deploy ROOT.war on Tomcat

Connect to App Server 1:

```bash
ssh tony@stapp01
```

Copy the WAR file into Tomcat's deployment directory:

```bash
sudo cp /tmp/ROOT.war /var/lib/tomcat/webapps/ROOT.war
```

Set the correct ownership:

```bash
sudo chown tomcat:tomcat /var/lib/tomcat/webapps/ROOT.war
```

Restore SELinux context:

```bash
sudo restorecon -v /var/lib/tomcat/webapps/ROOT.war
```

Restart Tomcat to deploy the application:

```bash
sudo systemctl restart tomcat
```

## 7. Verify Deployment

Check whether Tomcat is listening on port `6200`:

```bash
sudo ss -tulnp | grep 6200
```

Check the deployment directory:

```bash
ls -lah /var/lib/tomcat/webapps/
```

Verify that `ROOT.war` exists.

From the Jump host, test the application:

```bash
curl http://stapp01:6200
```

The application should return its HTML response directly from the base URL.

---

## Important Concepts Learned

### 1. Apache Tomcat
Tomcat is a Java Servlet container used to run Java web applications packaged as WAR files.

### 2. server.xml
The `server.xml` file contains Tomcat server configuration, including HTTP connector ports.

### 3. ROOT.war
Tomcat deploys `ROOT.war` as the root web application.

| WAR filename | Application URL |
|---|---|
| `ROOT.war` | `http://server:port/` |
| `sample.war` | `http://server:port/sample/` |

### 4. systemctl
Useful commands for managing Linux services:

```bash
sudo systemctl start tomcat
sudo systemctl stop tomcat
sudo systemctl restart tomcat
sudo systemctl enable tomcat
sudo systemctl status tomcat
```

### 5. SCP
Secure Copy Protocol transfers files between servers over SSH.

```bash
scp source_file username@server:/destination/
```

---

## Final Verification Checklist

- [x] Tomcat installed on App Server 1.
- [x] Tomcat port changed from 8080 to 6200.
- [x] Tomcat enabled and restarted.
- [x] ROOT.war transferred from Jump host.
- [x] ROOT.war deployed under Tomcat webapps.
- [ ] Verify application using `curl http://stapp01:6200`.

**Final objective:** Make the Java application accessible directly through `http://stapp01:6200`.