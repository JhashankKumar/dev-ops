# Archive Website Content Using a Bash Script

## Task Overview

Create a Bash script named `news_archive.sh` on **App Server 2
(`stapp02`)**.

The script must:

1.  Create a ZIP archive named `xfusioncorp_news.zip` from
    `/var/www/html/news`.
2.  Save the archive locally in `/archives/` on `stapp02`.
3.  Copy the archive to the Nautilus Storage Server (`ststor01`) as user
    `natasha`, into `/archives/`.
4.  Use passwordless SSH so the script runs without an interactive
    password prompt.
5.  Run as the App Server 2 user (`steve`).
6.  Not use `sudo` inside the script.

> The `/scripts` and `/archives` directories already exist. Install the
> `zip` package manually, outside the script.

## 1. Connect to App Server 2

Log in to App Server 2 and confirm the hostname:

``` bash
ssh steve@stapp02
hostname
```

Expected hostname:

``` text
stapp02
```

Confirm the source and destination directories:

``` bash
ls -ld /scripts /archives /var/www/html/news
```

## 2. Install the ZIP Package

Install `zip` manually on App Server 2:

``` bash
sudo yum install zip -y
```

Verify the installation:

``` bash
zip -v
```

The `sudo` command is used only for package installation, not inside the
script.

## 3. Configure Passwordless SSH

Generate an SSH key as `steve` on `stapp02`:

``` bash
ssh-keygen -t ed25519
```

Press **Enter** to accept the default key location. Press **Enter**
twice to leave the passphrase empty.

Copy the public key to the Storage Server account:

``` bash
ssh-copy-id natasha@ststor01
```

Enter the `natasha` account password when prompted.

Test the SSH connection:

``` bash
ssh natasha@ststor01
```

The connection should succeed without asking for a password. Once
connected, exit:

``` bash
exit
```

**Important:** Generate and install the key as `steve`, because `steve`
is the user who will execute the script. Do not run these SSH setup
commands with `sudo`.

## 4. Create the Bash Script

Create the script in `/scripts`:

``` bash
vi /scripts/news_archive.sh
```

Press `i` and add:

``` bash
#!/bin/bash

zip -r /archives/xfusioncorp_news.zip /var/www/html/news

scp /archives/xfusioncorp_news.zip natasha@ststor01:/archives/
```

Save and exit:

1.  Press `Esc`.
2.  Type `:wq`.
3.  Press `Enter`.

The script: - Recursively archives the website directory. - Saves the
ZIP file in the local `/archives/` directory. - Copies the ZIP file to
`/archives/` on `ststor01` as `natasha`.

There is no `sudo` command inside the script.

## 5. Make the Script Executable

Run as `steve`:

``` bash
chmod +x /scripts/news_archive.sh
```

Verify the permissions:

``` bash
ls -l /scripts/news_archive.sh
```

## 6. Execute the Script

Run the script as `steve`, without `sudo`:

``` bash
/scripts/news_archive.sh
```

The ZIP archive should be created and copied to the Storage Server
without an SSH password prompt.

## 7. Verify the Local Archive

On App Server 2 (`stapp02`):

``` bash
ls -lh /archives/xfusioncorp_news.zip
```

Optionally, inspect the archive contents:

``` bash
unzip -l /archives/xfusioncorp_news.zip
```

## 8. Verify the Remote Archive

Connect to the Storage Server:

``` bash
ssh natasha@ststor01
```

Check the archive:

``` bash
ls -lh /archives/xfusioncorp_news.zip
```

Exit the Storage Server:

``` bash
exit
```

## 9. Final Checklist

-   [ ] Working on App Server 2 (`stapp02`).
-   [ ] Source directory `/var/www/html/news` exists.
-   [ ] `zip` package is installed on App Server 2.
-   [ ] Passwordless SSH works from `steve@stapp02` to
    `natasha@ststor01`.
-   [ ] Script exists at `/scripts/news_archive.sh`.
-   [ ] Script is executable.
-   [ ] Script contains no `sudo` commands.
-   [ ] Script runs as `steve`.
-   [ ] Local archive exists at `/archives/xfusioncorp_news.zip` on
    `stapp02`.
-   [ ] Remote archive exists at `/archives/xfusioncorp_news.zip` on
    `ststor01`.

## Troubleshooting

### `zip: command not found`

Install the package outside the script:

``` bash
sudo yum install zip -y
```

### SSH asks for a password

Confirm that the key was generated and copied as `steve`:

``` bash
whoami
ls -l ~/.ssh/
ssh-copy-id natasha@ststor01
ssh natasha@ststor01
```

### Permission denied while creating the archive

Check that `steve` can read the website files and write to `/archives`:

``` bash
ls -ld /var/www/html/news /archives
```

Do not add `sudo` to the script. Resolve any required permissions
through the appropriate administrator or task environment.

### Permission denied while copying to the Storage Server

Check that `natasha` can write to `/archives` on `ststor01`:

``` bash
ssh natasha@ststor01
ls -ld /archives
```

## Important Notes

-   Use `news`, not `beta`, as the source directory.
-   Run the script from App Server 2 (`stapp02`).
-   Use the App Server 2 login user (`steve`) for SSH key setup and
    script execution.
-   The remote SSH account must be `natasha`.
-   Do not use `sudo` inside `/scripts/news_archive.sh`.
