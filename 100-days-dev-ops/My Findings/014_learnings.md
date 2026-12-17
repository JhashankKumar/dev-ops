# Day 14: Linux Process Troubleshooting

## Task Overview

**Environment:** Nautilus / Stratos Datacenter\
**Servers:** App Server 1 (`stapp01`), App Server 2 (`stapp02`), App
Server 3 (`stapp03`)\
**Service:** Apache HTTP Server (`httpd`)\
**Required port:** `3000`

The task was to troubleshoot the application servers so that Apache
could respond on TCP port `3000` on all three app servers.

### Important task constraints

-   Do not stop or disable the firewall.
-   Do not flush firewall rules.
-   Do not modify files under `/var/www/html`.
-   Diagnose the actual service, process, port, and firewall issue
    rather than bypassing the requirement.

------------------------------------------------------------------------

## 1. Understand the troubleshooting approach

When a service is unavailable, check these layers in order:

1.  Is the service installed and configured correctly?
2.  Is the service running?
3.  Is the expected process listening on the required port?
4.  Is another process occupying that port?
5.  Is the firewall allowing traffic to that port?
6.  Does the application respond locally and from another host?

A service can be running but still be unreachable because it is
listening on the wrong address or port, another process owns the port,
or firewall rules block traffic.

------------------------------------------------------------------------

## 2. Check Apache service status

Run on each app server:

``` bash
sudo systemctl status httpd
```

Useful service commands:

``` bash
sudo systemctl start httpd
sudo systemctl stop httpd
sudo systemctl restart httpd
sudo systemctl enable httpd
sudo systemctl enable --now httpd
```

-   `start` starts the service now.
-   `stop` stops the service.
-   `restart` restarts it.
-   `enable` configures it to start at boot.
-   `enable --now` enables and starts it immediately.

Check Apache configuration syntax before restarting:

``` bash
sudo httpd -t
```

Expected successful output:

``` text
Syntax OK
```

------------------------------------------------------------------------

## 3. Check which process is listening on port 3000

Use `ss` to inspect listening TCP sockets and their owning processes:

``` bash
sudo ss -ltnp | grep ':3000'
```

Options:

-   `-l`: listening sockets
-   `-t`: TCP sockets
-   `-n`: numeric addresses and ports
-   `-p`: process information

A more general command:

``` bash
sudo ss -tulnp
```

This displays listening TCP and UDP sockets with process details.

### Finding on App Server 1

Apache could not start because port `3000` was already occupied. The
socket inspection showed Sendmail listening on `127.0.0.1:3000`, with
its process ID shown in the output.

Apache's error included:

``` text
(98) Address already in use
AH00072: make_sock: could not bind to address
```

**Lesson:** `Address already in use` usually means another process has
already bound to the requested IP address and port. Identify that
process before changing service configuration.

------------------------------------------------------------------------

## 4. Find the conflicting process configuration

Search the Sendmail configuration for port `3000`:

``` bash
sudo grep -n '3000' /etc/mail/sendmail.mc
sudo grep -nE 'DaemonPortOptions|Port=' \
  /etc/mail/sendmail.mc /etc/mail/sendmail.cf 2>/dev/null
```

The relevant configuration was:

``` text
DAEMON_OPTIONS(`Port=3000,Addr=127.0.0.1, Name=MTA')dnl
```

This explained why Sendmail was occupying port `3000` on localhost.

### General troubleshooting lesson

Do not kill a process just because it occupies a required port. First
identify what it does and inspect its configuration. If the process is a
legitimate service, resolve the port conflict through its service
configuration.

------------------------------------------------------------------------

## 5. Understand how Sendmail configuration is generated

`sendmail.mc` is the macro configuration source. The generated
`sendmail.cf` is the configuration used by Sendmail.

After making an approved change to `sendmail.mc`, regenerate the
configuration:

``` bash
sudo make -C /etc/mail
```

Then restart Sendmail:

``` bash
sudo systemctl restart sendmail
sudo systemctl status sendmail
```

Verify port ownership again:

``` bash
sudo ss -ltnp | grep ':3000'
```

The goal is to ensure Sendmail no longer occupies the address and port
Apache needs.

> Do not blindly replace configuration values. Make only the change
> required by the task and preserve Sendmail's required functionality.

------------------------------------------------------------------------

## 6. Configure and start Apache on port 3000

Inspect Apache's listening-port configuration:

``` bash
sudo grep -nE '^[[:space:]]*Listen' /etc/httpd/conf/httpd.conf
```

The required directive is:

``` apache
Listen 3000
```

Edit the configuration if needed:

``` bash
sudo vi /etc/httpd/conf/httpd.conf
```

In `vi`: - Press `i` to enter insert mode. - Make the required edit. -
Press `Esc`. - Type `:wq` and press Enter to save and exit. - Use `:q!`
to exit without saving.

Validate and start Apache:

``` bash
sudo httpd -t
sudo systemctl enable --now httpd
sudo systemctl status httpd
```

Check the listener:

``` bash
sudo ss -ltnp | grep ':3000'
```

Apache should now own the expected listening socket.

------------------------------------------------------------------------

## 7. Troubleshoot firewall rules without disabling the firewall

Inspect the firewall implementation and rules:

``` bash
sudo iptables -L INPUT -n --line-numbers
sudo iptables -S INPUT
```

Check whether a firewall service is available:

``` bash
sudo systemctl status firewalld
sudo firewall-cmd --state
```

In this environment, `firewall-cmd` was unavailable, so inspect the
active iptables rules instead.

The investigation found that traffic to TCP port `3000` was being
rejected. The required approach was to allow the required traffic while
keeping the firewall enabled and preserving the existing policy.

### Example: allow a specific trusted source

If the task specifies a trusted source IP, insert an allow rule before
the applicable DROP or REJECT rule:

``` bash
sudo iptables -I INPUT <position> \
  -p tcp -s <trusted-source-ip> --dport 3000 -j ACCEPT
```

Replace `<position>` and `<trusted-source-ip>` with the values
established from the actual task environment. Do not copy an old IP or
line number without checking the current rules.

Verify the rule order:

``` bash
sudo iptables -L INPUT -n --line-numbers
```

**Important:** iptables processes rules in order. An earlier matching
DROP or REJECT rule can prevent a later ACCEPT rule from being reached.

Persist firewall changes using the mechanism configured on the server.
On systems using `iptables-services`, the rules are commonly saved with:

``` bash
sudo service iptables save
```

If that command is unavailable, inspect the server's installed service
and persistence configuration rather than assuming a different firewall
manager is active.

------------------------------------------------------------------------

## 8. Test Apache locally and remotely

Test the service locally on each app server:

``` bash
curl -I http://localhost:3000
```

Test the server by IP from the appropriate client or jump host:

``` bash
curl -I http://<app-server-ip>:3000
```

You can also test TCP connectivity with:

``` bash
telnet <app-server-ip> 3000
```

Interpret the results carefully:

  -----------------------------------------------------------------------
  Result                              What it usually indicates
  ----------------------------------- -----------------------------------
  Connection refused                  No process is accepting connections
                                      at that address and port, or the
                                      connection is actively rejected.

  Connection timed out                Traffic may be filtered, dropped,
                                      or unable to reach the host.

  HTTP 200                            HTTP request succeeded.

  HTTP 403                            Apache is reachable, but access to
                                      the requested resource is
                                      forbidden.

  Address already in use              Another process owns the requested
                                      listening address and port.
  -----------------------------------------------------------------------

### Findings from the three servers

-   **`stapp01`:** Apache failed to bind to port `3000`. Sendmail was
    listening on `127.0.0.1:3000`. The investigation also identified a
    firewall rule rejecting the required traffic.
-   **`stapp02`:** The server returned HTTP `403`, showing that an HTTP
    service was reachable but access to the requested resource was
    forbidden.
-   **`stapp03`:** The server also returned HTTP `403`, showing that an
    HTTP service was reachable but access to the requested resource was
    forbidden.

A `403 Forbidden` response is not the same as a port-connectivity
failure. Do not change `/var/www/html` when the task explicitly
prohibits it. Check the service and access-control configuration within
the allowed scope.

------------------------------------------------------------------------

## 9. Useful command reference

  Purpose                        Command
  ------------------------------ ---------------------------------------------
  Check service status           `sudo systemctl status httpd`
  Start Apache                   `sudo systemctl start httpd`
  Restart Apache                 `sudo systemctl restart httpd`
  Enable Apache at boot          `sudo systemctl enable httpd`
  Validate Apache config         `sudo httpd -t`
  Show listening TCP ports       `sudo ss -ltnp`
  Find process on port 3000      `sudo ss -ltnp \| grep ':3000'`
  Search Sendmail config         `sudo grep -n '3000' /etc/mail/sendmail.mc`
  Regenerate Sendmail config     `sudo make -C /etc/mail`
  Inspect iptables rules         `sudo iptables -L INPUT -n --line-numbers`
  Inspect iptables rule syntax   `sudo iptables -S INPUT`
  Test HTTP response             `curl -I http://localhost:3000`
  Test remote TCP connection     `telnet <ip> 3000`

------------------------------------------------------------------------

## 10. Key learnings

1.  A service being installed does not mean it is running or reachable.
2.  Use `systemctl status` to inspect service state and logs.
3.  Use `ss -ltnp` to identify which process owns a listening port.
4.  `Address already in use` points to a port-binding conflict; identify
    the process before taking action.
5.  Configuration source files and generated configuration files may be
    different. Regenerate generated files after changing their source.
6.  Apache must listen on the required port using the correct `Listen`
    directive.
7.  Firewall rules are evaluated in order. An allow rule must be placed
    before a matching blocking rule.
8.  Keep the firewall enabled; add only the required, appropriately
    scoped rule.
9.  `curl` distinguishes HTTP responses from basic TCP connectivity
    failures.
10. HTTP `403` means the server responded but denied access. It does not
    mean Apache is down.
11. Always validate configuration before restarting a service.
12. Recheck service status, port ownership, firewall rules, and remote
    connectivity after every fix.

------------------------------------------------------------------------

## 11. Troubleshooting checklist

-   [ ] Confirmed Apache service status on all app servers.
-   [ ] Validated Apache configuration using `httpd -t`.
-   [ ] Confirmed Apache is configured to listen on port `3000`.
-   [ ] Identified the process that occupied port `3000` on `stapp01`.
-   [ ] Inspected the Sendmail configuration responsible for the
    conflict.
-   [ ] Checked firewall rules and their order.
-   [ ] Kept the firewall enabled and avoided flushing rules.
-   [ ] Avoided modifying `/var/www/html`.
-   [ ] Checked local HTTP responses with `curl`.
-   [ ] Checked remote connectivity to port `3000`.

## Final takeaway

**Linux process troubleshooting is about tracing the complete path from
process to port to firewall to application response.** Identify the
actual owner of a port, inspect the relevant configuration, make the
smallest permitted change, and verify the result from both the server
and a remote client.
