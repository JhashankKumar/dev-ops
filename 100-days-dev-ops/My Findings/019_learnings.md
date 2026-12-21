# Today's DevOps & Cloud Tasks — Learnings & Command Reference

This guide summarizes the infrastructure, database, Git, and AWS tasks completed today, including exact commands and key troubleshooting takeaways.

---

## 1. Git Operations

### A. Cloning a Bare Local Repository as a Non-Root User (`ststor01`)
* **Objective:** Clone `/opt/games.git` into `/usr/src/kodekloudrepos/games` as `natasha` without `sudo`.
* **Commands:**
  ```bash
  ssh natasha@ststor01
  git clone /opt/games.git /usr/src/kodekloudrepos/games
  git -C /usr/src/kodekloudrepos/games rev-parse --is-bare-repository
  ```
* **Takeaway:** Never use `sudo` when a non-root user must own the cloned repository; `sudo` creates files owned by `root` and breaks subsequent Git operations for that user.

### B. Fetching a Pull Request Branch from a Fork (`Chirantana-g-156:main`)
* **Objective:** Pull changes from an unmerged fork PR locally when `git fetch` does not list the fork's branch.
* **Commands:**
  ```bash
  # Fetch directly via GitHub PR number
  git fetch origin pull/<PR_NUMBER>/head:pr-<PR_NUMBER>
  git switch pr-<PR_NUMBER>
  ```
* **Takeaway:** Standard `git fetch origin` only fetches branches on `origin`. Use `refs/pull/<PR_NUMBER>/head` to test any fork PR locally without adding the fork as a remote.

### C. Pushing a Sample File to `master` (`ststor01`)
* **Objective:** Copy `/tmp/index.html` from `jump_host` to `/usr/src/kodekloudrepos/ecommerce` on `ststor01`, commit, and push to `master`.
* **Commands:**
  ```bash
  # On jump_host
  scp /tmp/index.html natasha@ststor01:/tmp/index.html

  # On ststor01
  sudo mv /tmp/index.html /usr/src/kodekloudrepos/ecommerce/index.html
  cd /usr/src/kodekloudrepos/ecommerce
  sudo git add index.html
  sudo git commit -m "Add sample index.html"
  sudo git push origin master
  ```

### D. Forking a Repository in Gitea (`jon`)
* **Objective:** Fork `sarah/story-blog` under user `jon`.
* **UI / API Approach:** Sign in as `jon` (`Jon_pass123`) → open `sarah/story-blog` → click **Fork**, or call the Gitea REST API:
  ```bash
  curl -i -u "jon:Jon_pass123" \
    -X POST "${GITEA_URL}/api/v1/repos/sarah/story-blog/forks" \
    -H "Content-Type: application/json" \
    -d '{"name": "story-blog"}'
  ```

---

## 2. Nginx HTTP Load Balancer Configuration (`stlb01`)

* **Objective:** Install Nginx on `stlb01` and configure HTTP load balancing in `/etc/nginx/nginx.conf` across `stapp01`, `stapp02`, and `stapp03` (port `8087`) without altering Apache ports.
* **Configuration (`/etc/nginx/nginx.conf`):**
  ```nginx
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
  ```
* **Validation & Verification:**
  ```bash
  sudo nginx -t && sudo systemctl enable --now nginx
  curl -i http://stlb01:80
  ```
* **Key Takeaways:**
  * Nginx allows only **one** top-level `http { ... }` block (`"http" directive is duplicate` / `"http" directive is not allowed here` occurs if pasted outside or inside another `http` block).
  * Always run `sudo nginx -t` before starting or reloading Nginx, and keep a `.bak` copy of `/etc/nginx/nginx.conf`.

---

## 3. Database Administration (`stdb01`)

### A. PostgreSQL User & Database Creation (Without Restarting Service)
* **Commands:**
  ```bash
  sudo -i -u postgres
  psql -c "CREATE DATABASE kodekloud_db4;"
  psql -c "CREATE ROLE kodekloud_roy LOGIN PASSWORD 'TmPcZjtRQx';"
  psql -c "GRANT ALL PRIVILEGES ON DATABASE kodekloud_db4 TO kodekloud_roy;"
  psql -c "ALTER DATABASE kodekloud_db4 OWNER TO kodekloud_roy;"
  ```
* **Takeaway:** Running `psql` directly as a regular Linux user (e.g., `peter`) fails peer/password auth for that OS username. Switch to the `postgres` OS user with `sudo -i -u postgres` first.

### B. MariaDB Installation & Setup
* **Commands:**
  ```bash
  sudo yum install -y mariadb-server
  sudo systemctl enable --now mariadb
  sudo mysql -e "CREATE DATABASE kodekloud_db1;"
  sudo mysql -e "CREATE USER 'kodekloud_tim'@'%' IDENTIFIED BY 'GyQkFRVNr3';"
  sudo mysql -e "CREATE USER 'kodekloud_tim'@'localhost' IDENTIFIED BY 'GyQkFRVNr3';"
  sudo mysql -e "GRANT ALL PRIVILEGES ON kodekloud_db1.* TO 'kodekloud_tim'@'%';"
  sudo mysql -e "GRANT ALL PRIVILEGES ON kodekloud_db1.* TO 'kodekloud_tim'@'localhost';"
  sudo mysql -e "FLUSH PRIVILEGES;"
  ```

---

## 4. Hosting Multiple Static Sites on Apache (`httpd`)

* **Objective:** Install `httpd` on App Server 2 (`stapp02`) and App Server 3 (`stapp03`), change the listening port (`8085` on `stapp02`, `5003` on `stapp03`), and host static backups under `/var/www/html/<site>/`.
* **Commands (Example for `stapp02` on port `8085`):**
  ```bash
  # 1. Copy backups from jump_host
  scp -r /home/thor/beta /home/thor/games steve@stapp02:/tmp/

  # 2. Install httpd and configure port on stapp02
  ssh steve@stapp02
  sudo yum install -y httpd
  sudo sed -i 's/^Listen 80/Listen 8085/' /etc/httpd/conf/httpd.conf

  # 3. Deploy sites and set permissions
  sudo mv /tmp/beta /var/www/html/beta
  sudo mv /tmp/games /var/www/html/games
  sudo chown -R apache:apache /var/www/html/beta /var/www/html/games
  sudo chmod -R 755 /var/www/html/beta /var/www/html/games

  # 4. Validate, start, and verify
  sudo httpd -t && sudo systemctl enable --now httpd
  curl -i http://localhost:8085/beta/
  curl -i http://localhost:8085/games/
  ```
* **Key Takeaway:** Avoid pasting multi-line commands together with `ssh user@host`—commands pasted immediately after `ssh` are consumed before the interactive password prompt finishes and will not execute on the remote host.

---

## 5. AWS EC2 Stop Protection (`us-east-1`)

* **Objective:** Enable stop protection (`disable-api-stop`) on EC2 instance `datacenter-ec2` in `us-east-1`.
* **Commands:**
  ```bash
  INSTANCE_ID=$(aws ec2 describe-instances \
    --region us-east-1 \
    --filters "Name=tag:Name,Values=datacenter-ec2" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
    --query "Reservations[0].Instances[0].InstanceId" \
    --output text)

  aws ec2 modify-instance-attribute \
    --region us-east-1 \
    --instance-id "$INSTANCE_ID" \
    --disable-api-stop
  ```
* **Takeaway:** `disable-api-stop` protects an instance from accidental stop calls, whereas `disable-api-termination` protects against instance termination.