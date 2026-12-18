# MariaDB Server Setup & Configuration on Stratos DC (`stdb01`)

## Scenario & Objective

Set up a MariaDB database server on the Nautilus DB Server (`stdb01`) in Stratos Datacenter with a dedicated database and user.

### Requirements

* **Server:** `stdb01` (Nautilus DB Server)
* **Service:** Install, start, and enable MariaDB (`mariadb-server`)
* **Database:** `kodekloud_db1`
* **User:** `kodekloud_tim` with password `GyQkFRVNr3`
* **Privileges:** Full permissions (`ALL PRIVILEGES`) for `kodekloud_tim` on `kodekloud_db1`

## Step-by-Step Commands

### 1. Install and Start MariaDB

```bash
sudo yum install -y mariadb-server
sudo systemctl enable --now mariadb
sudo systemctl is-active mariadb
```

*Expected output:* `active`

### 2. Create Database, User, and Grant Permissions

```bash
sudo mysql -e "CREATE DATABASE kodekloud_db1;"
sudo mysql -e "CREATE USER 'kodekloud_tim'@'%' IDENTIFIED BY 'GyQkFRVNr3';"
sudo mysql -e "CREATE USER 'kodekloud_tim'@'localhost' IDENTIFIED BY 'GyQkFRVNr3';"
sudo mysql -e "GRANT ALL PRIVILEGES ON kodekloud_db1.* TO 'kodekloud_tim'@'%';"
sudo mysql -e "GRANT ALL PRIVILEGES ON kodekloud_db1.* TO 'kodekloud_tim'@'localhost';"
sudo mysql -e "FLUSH PRIVILEGES;"
```

### 3. Verify Database, Grants, and Login

```bash
sudo mysql -e "SHOW DATABASES LIKE 'kodekloud_db1';"
sudo mysql -e "SHOW GRANTS FOR 'kodekloud_tim'@'%';"
mysql -u kodekloud_tim -p'GyQkFRVNr3' -e "SHOW DATABASES;"
```

*Expected checks:*
* `kodekloud_db1` is listed.
* `SHOW GRANTS` confirms `ALL PRIVILEGES ON \`kodekloud_db1\`.*`.
* Logging in as `kodekloud_tim` succeeds and displays `kodekloud_db1`.

## Key Takeaways

* **Use both `'%'` and `'localhost'` hosts:** In MariaDB/MySQL, `'user'@'%'` matches remote TCP connections while `'user'@'localhost'` matches local Unix socket connections. Creating and granting both ensures the user can connect locally on `stdb01` and remotely from Stratos DC app servers.
* **Non-interactive execution with `mysql -e`:** Running SQL statements via `sudo mysql -e "..."` is faster, less error-prone, and easily scriptable compared to opening an interactive SQL shell.
* **Always verify with the new user:** Running `mysql -u kodekloud_tim -p'GyQkFRVNr3' -e "SHOW DATABASES;"` confirms both the password and database visibility end-to-end.
* **Apply privilege changes:** `FLUSH PRIVILEGES;` reloads the grant tables immediately to guarantee new permissions take effect without restarting the `mariadb` service.