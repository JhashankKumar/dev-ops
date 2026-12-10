# Linux / DevOps Lab Learnings: Apache on Port 3000

## 1. Task objective

Troubleshoot an Apache HTTP Server that is not reachable on TCP port
`3000` on one application server in the Stratos Datacenter.

Application servers:

-   `stapp01`
-   `stapp02`
-   `stapp03`

The required checks are performed from the Jump host:

``` bash
curl -I --connect-timeout 5 http://stapp01:3000
curl -I --connect-timeout 5 http://stapp02:3000
curl -I --connect-timeout 5 http://stapp03:3000
```

Constraints:

-   Do not stop or disable the firewall.
-   Do not flush firewall rules.
-   Allow only the required Apache port.
-   Do not modify website content under `/var/www/html`.
-   Fix the underlying service, port, or firewall problem.

------------------------------------------------------------------------

## 2. Understand the server roles

There are two different environments in this task:

  -----------------------------------------------------------------------
  Machine                 Purpose                 What to run there
  ----------------------- ----------------------- -----------------------
  Jump host               Access and test         SSH and remote `curl`
  (`thor@jump-host`)      application servers     tests

  App server              Runs Apache and its     `systemctl`, `ss`,
  (`tony@stapp01`, etc.)  firewall                `httpd`, `iptables`
  -----------------------------------------------------------------------

Always check the shell prompt before running commands.

Example:

``` text
thor@jump-host ~$
[tony@stapp01 ~]$
```

Commands such as `systemctl status httpd`, `ss`, and `httpd -t` must be
run on the application server, not on the Jump host.

The Jump host may not run systemd and may not have Apache or the `ss`
utility installed. An error such as:

``` text
System has not been booted with systemd as init system (PID 1).
```

does not mean the application server's systemd is broken. It means the
command was run on the wrong machine for that check.

Connect to the app server:

``` bash
ssh tony@stapp01
```

Return to the Jump host:

``` bash
exit
```

------------------------------------------------------------------------

## 3. Identify which application server is faulty

From the Jump host, test all three servers:

``` bash
curl -I --connect-timeout 5 http://stapp01:3000
curl -I --connect-timeout 5 http://stapp02:3000
curl -I --connect-timeout 5 http://stapp03:3000
```

Observed results during investigation:

  ----------------------------------------------------------------------------------
  Server                  Response                           Meaning
  ----------------------- ---------------------------------- -----------------------
  `stapp01`               `curl: (7) ... No route to host`   Connection was blocked
                                                             or rejected;
                                                             investigate service and
                                                             firewall

  `stapp02`               `HTTP/1.1 403 Forbidden`           Apache answered the
                                                             HTTP request

  `stapp03`               `HTTP/1.1 403 Forbidden`           Apache answered the
                                                             HTTP request
  ----------------------------------------------------------------------------------

### Important: HTTP 403 is not a connection failure

An HTTP `403 Forbidden` response means the client reached an HTTP server
and received an HTTP response, but the server denied access to the
requested resource.

For a connectivity-only check, `200 OK` is not always required. A `403`
still proves that an HTTP server is responding on that port.

Do not change `/var/www/html` just to turn a `403` into a `200`; the
task specifically says not to change website content.

------------------------------------------------------------------------

## 4. Diagnose Apache on the faulty server

Connect to `stapp01`:

``` bash
ssh tony@stapp01
```

Check Apache service status:

``` bash
sudo systemctl status httpd --no-pager
```

Check which process owns port 3000:

``` bash
sudo ss -tulnp | grep ':3000'
```

Check Apache's configured listening port:

``` bash
sudo grep -n '^[[:space:]]*Listen' /etc/httpd/conf/httpd.conf
```

Validate Apache configuration syntax:

``` bash
sudo httpd -t
```

Observed results:

``` text
Listen 3000
Syntax OK
```

Apache was configured to listen on port `3000`, and its configuration
syntax was valid. However, the service had failed to start with:

``` text
(98) Address already in use
AH00072: make_sock: could not bind to address [::]:3000
AH00072: make_sock: could not bind to address 0.0.0.0:3000
no listening sockets available
```

### What does "Address already in use" mean?

A different process is already bound to the port Apache needs. Two
services cannot normally bind to the same IP address and port
combination.

The next step is to identify the process. Do not kill it without
understanding what service it belongs to.

------------------------------------------------------------------------

## 5. Find the process using port 3000

The port check showed:

``` text
LISTEN 0 10 127.0.0.1:3000 0.0.0.0:* users:(("sendmail",pid=106855,fd=4))
```

Identify the process:

``` bash
ps -fp 106855
```

Check its service:

``` bash
sudo systemctl status sendmail --no-pager
```

Observed process:

``` text
sendmail: accepting connections
```

This established that Sendmail---not Apache---was occupying
`127.0.0.1:3000`.

### Why checking the process matters

Do not immediately run:

``` bash
sudo kill -9 <PID>
```

The process may be a legitimate system service. Find its owning service
and inspect its configuration first.

Useful commands:

``` bash
sudo ss -ltnp 'sport = :3000'
ps -fp <PID>
sudo systemctl status <service-name> --no-pager
```

------------------------------------------------------------------------

## 6. Find the Sendmail port misconfiguration

Inspect Sendmail's source and generated configuration:

``` bash
sudo grep -nE 'DaemonPortOptions|O DaemonPortOptions|Port=|port=' \
  /etc/mail/sendmail.mc /etc/mail/sendmail.cf 2>/dev/null

sudo grep -n '3000' /etc/mail/sendmail.mc /etc/mail/sendmail.cf
```

The investigation found:

``` text
/etc/mail/sendmail.mc:
DAEMON_OPTIONS(`Port=3000,Addr=127.0.0.1, Name=MTA')dnl

/etc/mail/sendmail.cf:
O DaemonPortOptions=Port=3000,Addr=127.0.0.1, Name=MTA
```

This showed that Sendmail had been configured to use port `3000`, which
conflicted with Apache.

### Proposed correction

Sendmail's normal SMTP service name is `smtp`, conventionally TCP port
`25`. The proposed change was to retain the localhost-only binding but
restore the standard SMTP service port:

``` bash
sudo sed -i \
  's/Port=3000,Addr=127.0.0.1/Port=smtp,Addr=127.0.0.1/' \
  /etc/mail/sendmail.mc
```

Regenerate the generated configuration:

``` bash
sudo make -C /etc/mail
```

Restart Sendmail:

``` bash
sudo systemctl restart sendmail
```

Verify that Sendmail no longer owns port 3000:

``` bash
sudo ss -ltnp 'sport = :3000'
```

**Study note:** `/etc/mail/sendmail.mc` is the macro/source
configuration; `/etc/mail/sendmail.cf` is generated configuration. When
changing the `.mc` file, regenerate the `.cf` file using the system's
Makefile rather than editing generated output alone.

The conversation records this correction as the proposed fix; the final
Sendmail restart and post-change port check were not confirmed in the
shared outputs.

------------------------------------------------------------------------

## 7. Understand the firewall problem

After the service/port conflict was investigated, the Jump host still
reported:

``` text
curl: (7) Failed to connect to stapp01 port 3000: No route to host
```

On `stapp01`, `firewall-cmd` was unavailable:

``` text
sudo: firewall-cmd: command not found
```

Instead of assuming firewalld was managing the firewall, inspect the
available firewall rules:

``` bash
sudo systemctl status firewalld --no-pager
sudo iptables -S
sudo iptables -L INPUT -n --line-numbers
```

The observed iptables rules included:

``` text
-P INPUT ACCEPT
-A INPUT -m state --state RELATED,ESTABLISHED -j ACCEPT
-A INPUT -p icmp -j ACCEPT
-A INPUT -i lo -j ACCEPT
-A INPUT -p tcp -m state --state NEW -m tcp --dport 22 -j ACCEPT
-A INPUT -j REJECT --reject-with icmp-host-prohibited
```

### Interpret the rules

-   `INPUT` controls traffic coming into this server.
-   `RELATED,ESTABLISHED` allows traffic belonging to existing or
    related connections.
-   `-i lo` allows loopback traffic.
-   `--dport 22` allows new SSH connections.
-   The final `REJECT` rejects new inbound traffic not accepted by an
    earlier rule.

There was no allow rule for new inbound TCP connections to port `3000`.
Therefore, the firewall rules explained why external requests to the
Apache port could be rejected.

### Proposed narrow firewall correction

The command provided during troubleshooting was:

``` bash
sudo iptables -I INPUT 5 -p tcp --dport 3000 \
  -m state --state NEW -j ACCEPT
```

This inserts an allow rule at position 5, before the final REJECT rule
in the observed ruleset.

Verify the rule order:

``` bash
sudo iptables -L INPUT -n --line-numbers
```

The TCP port `3000` ACCEPT rule must appear before the final REJECT
rule.

**Important:** This iptables command changes the active runtime rules.
It may not survive a reboot. Check the environment's supported
persistence mechanism before assuming the change is permanent.

Do not use any of these destructive shortcuts:

``` bash
sudo iptables -F
sudo systemctl stop firewalld
sudo systemctl disable firewalld
```

They violate the task's firewall constraints and can remove important
security protections.

------------------------------------------------------------------------

## 8. Start and verify Apache

After resolving the port conflict and allowing the required traffic,
verify Apache:

``` bash
sudo httpd -t
sudo systemctl restart httpd
sudo systemctl status httpd --no-pager
```

To enable Apache at boot, if required:

``` bash
sudo systemctl enable httpd
```

Check the listener:

``` bash
sudo ss -ltnp 'sport = :3000'
```

Apache should listen on port `3000` on an address reachable from other
machines, commonly `0.0.0.0:3000` and/or `[::]:3000`, rather than only
`127.0.0.1:3000`.

### Local tests on stapp01

``` bash
curl -I --connect-timeout 5 http://127.0.0.1:3000
```

Find the server's primary IP and test that address:

``` bash
hostname -I
curl -I --connect-timeout 5 http://<stapp01-ip>:3000
```

A successful local request but failed remote request usually points
toward a network binding or firewall issue rather than an Apache content
issue.

------------------------------------------------------------------------

## 9. Final end-to-end verification

Return to the Jump host:

``` bash
exit
```

Run all three tests:

``` bash
curl -I --connect-timeout 5 http://stapp01:3000
curl -I --connect-timeout 5 http://stapp02:3000
curl -I --connect-timeout 5 http://stapp03:3000
```

Expected outcome: each server returns an HTTP response. `200 OK` is
ideal, but `403 Forbidden` still demonstrates that the HTTP service is
reachable.

Also verify that Apache is actually the process listening on port `3000`
on each app server if the task requires Apache specifically.

### Verification status from the recorded session

-   `stapp02`: returned `HTTP/1.1 403 Forbidden`.
-   `stapp03`: returned `HTTP/1.1 403 Forbidden`.
-   `stapp01`: Sendmail was identified as occupying port `3000`; an
    iptables rule was proposed to allow the port.
-   Final successful `stapp01` Apache status, listener output, and
    all-three-server curl results were not shared.

Do not mark the task fully verified until the final tests succeed.

------------------------------------------------------------------------

## 10. Common errors and what they teach

### A. Running app-server commands on the Jump host

Example errors:

``` text
System has not been booted with systemd as init system (PID 1).
sudo: ss: command not found
sudo: httpd: command not found
```

Lesson: check the prompt and SSH to the correct app server before
running service diagnostics.

### B. Accidentally joining two commands

Incorrect:

``` bash
sudo systemctl restart sendmailsudo systemctl status firewalld
```

The shell interprets the joined text as malformed command arguments or
service names.

Correct: run one command per line:

``` bash
sudo systemctl restart sendmail
sudo systemctl status firewalld --no-pager
```

### C. Treating every curl error as an Apache configuration problem

-   `Connection refused`: often no process is listening, or a firewall
    actively rejects the connection.
-   `No route to host`: can be caused by routing problems or an ICMP
    rejection from a firewall.
-   `HTTP 403`: an HTTP server responded but denied access.
-   `HTTP 200`: an HTTP server responded successfully with the requested
    resource.

Always combine curl with `ss`, service status, and firewall inspection.

### D. Treating `httpd -t` as proof that Apache is running

`Syntax OK` means the Apache configuration parses successfully. It does
not prove that Apache started or that the port is reachable.

Use all three checks:

``` bash
sudo httpd -t
sudo systemctl status httpd --no-pager
sudo ss -ltnp 'sport = :3000'
```

### E. Assuming firewalld is installed

`firewall-cmd: command not found` means that command is unavailable.
Inspect the actual firewall stack and rules, for example with
`iptables -S`.

### F. Ignoring the final firewall rule order

An allow rule placed after a catch-all REJECT rule will not help. Insert
the allow rule before the REJECT and inspect the numbered rules
afterward.

------------------------------------------------------------------------

## 11. Reusable troubleshooting checklist

Use this sequence for future service connectivity incidents:

1.  Test the endpoint from the client/Jump host.
2.  Identify which server is failing.
3.  SSH into that application server.
4.  Check service status.
5.  Check whether the required port is listening.
6.  Identify the process that owns the port.
7.  Validate the service configuration.
8.  Inspect the relevant service configuration files.
9.  Check firewall rules and rule order.
10. Apply the smallest safe correction.
11. Restart or reload only the affected service.
12. Test locally on the app server.
13. Test remotely from the Jump host.
14. Verify every required server.
15. Check whether firewall changes persist across reboot.

## 12. Key commands to remember

``` bash
# Connectivity from Jump host
curl -I --connect-timeout 5 http://stapp01:3000

# Connect to app server
ssh tony@stapp01

# Service status
sudo systemctl status httpd --no-pager

# Listening ports and process ownership
sudo ss -tulnp
sudo ss -ltnp 'sport = :3000'

# Process details
ps -fp <PID>

# Apache syntax validation
sudo httpd -t

# Apache listener configuration
sudo grep -n '^[[:space:]]*Listen' /etc/httpd/conf/httpd.conf

# Firewall inspection
sudo iptables -S
sudo iptables -L INPUT -n --line-numbers

# Sendmail configuration search
sudo grep -n '3000' /etc/mail/sendmail.mc /etc/mail/sendmail.cf

# Regenerate Sendmail configuration
sudo make -C /etc/mail

# Restart services
sudo systemctl restart sendmail
sudo systemctl restart httpd

# Return to Jump host
exit
```

------------------------------------------------------------------------

## Final takeaway

A service connectivity problem can have multiple independent causes. In
this incident, Apache was configured for port `3000`, but Sendmail was
also configured to use that port on localhost. Separately, the observed
iptables INPUT chain allowed SSH but rejected other new inbound
connections, including the Apache port.

The correct troubleshooting approach is to identify the process owning
the port, inspect its configuration, validate the web server, inspect
firewall rule order, make only the required changes, and verify
connectivity from the original client. Never assume that a valid
configuration file means the service is running, or that a local test
proves remote connectivity.
