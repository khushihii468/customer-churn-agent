# RetailIQ on one EC2 instance in Mumbai

This runbook uses one On-Demand `t4g.small` instance with Ubuntu Server 24.04 LTS ARM64, 20 GiB of encrypted `gp3` storage, and the existing Docker Compose stack. RetailIQ serves the frozen historical UCI demo. The deployment does not need the source workbook, a model binary, or a training environment.

## Capacity and ARM64 compatibility

**2 GiB is sufficient for this low-traffic historical demo.** Use the serial build commands below and keep 2 GiB of swap for occasional spikes. The swap is extra disk space for the operating system to use when RAM fills up.

| Local ARM64 check | Measured result |
|---|---:|
| PostgreSQL, FastAPI and Nginx combined at idle | About 177 MiB RAM |
| Same containers under a six-client test with 303 successful dashboard API requests | About 195 MiB RAM at the highest sample |
| Clean, sequential React and API/bootstrap builds on two CPUs | 1.06 GiB peak inside a 1.25 GiB builder limit, with swap disabled for the builder |
| Production images and database | About 570 MB of image layers before any cross-image savings, plus 66 MiB of PostgreSQL data |
| Separate clean builder cache | About 875 MB |

The native Linux ARM64 build exercised Python 3.12, the locked Python packages, Node 22 and the locked npm dependencies. PostgreSQL 16 Alpine, the API/bootstrap images and Nginx ran on ARM64. I tested the Caddy configuration and a local TLS proxy on ARM64. Ubuntu publishes an ARM64 Caddy package. These are local measurements, and the Ubuntu host, Docker daemon, Caddy and traffic add their own overhead. A 20 GiB root volume leaves room for those packages, swap, build layers, logs, and system updates. [Docker ARM64 support](https://docs.docker.com/engine/install/ubuntu/), [Ubuntu Caddy package](https://packages.ubuntu.com/noble/caddy)

## AWS Console steps

1. Open **Billing and Cost Management → Credits**. Check the eligible services and expiration of your credit. If you set a budget, open **Budgets → Create budget → Monthly cost budget** and configure a USD 20 monthly email alert. A budget alert does not stop resource usage. [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html)
2. Open **EC2** and set the region in the top-right selector to **Asia Pacific (Mumbai)** (`ap-south-1`). Choose **Instances → Launch instances** and name it `retailiq-demo`. [Instance availability by region](https://docs.aws.amazon.com/ec2/latest/instancetypes/ec2-instance-regions.html)
3. Under **Application and OS Images**, select the official Canonical **Ubuntu Server 24.04 LTS** Quick Start image and **64-bit (Arm)** architecture. Choose the standard Ubuntu image. Set **Instance type** to `t4g.small` and keep the On-Demand purchase option. [Canonical AMI guidance](https://documentation.ubuntu.com/aws/aws-how-to/instances/launch-ubuntu-ec2-instance/)
4. Under **Key pair (login)**, choose an existing key you control or **Create new key pair**, select **ED25519** and **.pem**, and save `retailiq-mumbai.pem` privately on your computer. The console downloads the private key once. [AWS key pairs](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-key-pairs.html)
5. Under **Network settings → Edit**, choose an existing public subnet with an internet-gateway route, such as a public subnet in the default VPC. Set **Auto-assign public IP → Enable** and create security group `retailiq-demo`. Set **SSH / TCP 22** to **My IP** (your public IPv4 `/32`). For a public HTTPS demo, also allow **HTTP / TCP 80** and **HTTPS / TCP 443** from `0.0.0.0/0`. Leave those two rules out for an SSH-tunnel-only demo. Keep the default outbound rules. PostgreSQL, Uvicorn, and port 3000 need no inbound rules. [EC2 launch settings](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-launch-instance-wizard.html)
6. In **Configure storage**, set the root volume to **20 GiB**, type **gp3**, and keep 3,000 IOPS and 125 MiB/s. In the expanded storage settings, enable encryption with the default EBS key and keep **Delete on termination → Yes**. Copy out anything you want to keep before terminating. [Amazon EBS pricing](https://aws.amazon.com/ebs/pricing/)
7. Under **Advanced details**, set **Credit specification → Standard**, **Metadata version → V2 only (token required)**, **Metadata response hop limit → 1**, and **Termination protection → Enable**. Leave **IAM instance profile** and **User data** empty. Basic monitoring is sufficient. Standard mode avoids surplus CPU-credit charges, although sustained builds can slow when credits run out. [EC2 configuration parameters](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-launch-parameters.html)
8. Review the summary, choose **Launch instance**, and wait in **Instances** for the instance to be running and its status checks to pass. Copy **Public IPv4 address** from the **Details** tab. Until you choose to launch, these instructions create no resources.

## Connect and install Docker

On your computer, replace the IPv4 placeholder and adjust the key path to match your download.

```bash
EC2_IP='YOUR_EC2_PUBLIC_IPV4'
KEY="$HOME/.ssh/retailiq-mumbai.pem"
chmod 400 "$KEY"
ssh -i "$KEY" "ubuntu@$EC2_IP"
```

On EC2, confirm `uname -m` returns `aarch64`. Then install Docker Engine and the Compose plugin from Docker's Ubuntu repository. [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

```bash
uname -m
sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get install -y ca-certificates curl make openssl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
exit
```

Reconnect over SSH before running Docker. The `docker` group gives administrator-level access. Keep membership limited to your deployment login. [Docker Linux post-install steps](https://docs.docker.com/engine/install/linux-postinstall/)

Add 2 GiB of swap on the fresh host to absorb occasional build and system update spikes. Run the following once after reconnecting. If the host already shows usable swap, skip the creation commands.

```bash
swapon --show
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
printf '%s\n' '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
free -h
docker compose version
```

## Copy the application and start it

Run these commands from a RetailIQ checkout whose current commit includes this runbook and the deployment configuration. The archive contains only files from that commit. It excludes local secrets, Git history, and the original dataset. There is no GitHub credential to install on EC2. Preserve the archive's file modes so the non-root migration container can read its configuration, even if your shell uses a restrictive default file mode.

```bash
bundle=$(mktemp /tmp/retailiq-ec2.XXXXXX)
git archive --format=tar.gz -o "$bundle" HEAD
scp -i "$KEY" "$bundle" "ubuntu@$EC2_IP:retailiq-app.tar.gz"
ssh -i "$KEY" "ubuntu@$EC2_IP" 'install -d -m 0700 ~/retailiq && tar --same-permissions --no-same-owner -xzf ~/retailiq-app.tar.gz -C ~/retailiq'
```

Then SSH back into EC2 and run the following from `~/retailiq`. The local `.env` selects the EC2 logging override and the loopback-only listener. The Make target generates a fresh random 32-byte PostgreSQL secret in `.secrets/postgres_password`. Build the images one at a time to limit peak memory. Starting Compose applies migrations and loads the 4,404 historical predictions. Preserve the secret with the volume. Updating the secret file alone will leave the initialized database using its previous password.

```bash
cd ~/retailiq
umask 077
cat > .env <<'EOF'
COMPOSE_FILE=docker-compose.yml:infra/ec2/compose.ec2.yml
RETAILIQ_WEB_BIND=127.0.0.1
RETAILIQ_WEB_PORT=3000
EOF
docker compose config --quiet
make .secrets/postgres_password
docker compose build web
docker compose build bootstrap
docker compose build api
docker compose up --no-build -d --wait
docker compose ps -a
curl -fsS http://127.0.0.1:3000/api/v1/health/ready
curl -fsS http://127.0.0.1:3000/api/v1/scoring-runs
```

PostgreSQL, API and web should show `healthy`, and `bootstrap` should show `Exited (0)`. EBS backs the Docker database volume. The [EC2 Compose override](../../infra/ec2/compose.ec2.yml) limits each container's logs to approximately 30 MB before compression. The base Compose file continues to supply the database, API and web health checks.

## HTTPS and networking

For a public demo, use a DNS name you control. At your DNS provider, add an `A` record such as `retailiq.your-domain.com` pointing to the instance's public IPv4 address. A TTL of 300 seconds helps when the address changes. Use an `AAAA` record only if this instance also serves the site over IPv6. Allow TCP 80 and 443 on the security group, then run on EC2:

```bash
sudo apt-get install -y caddy
cd ~/retailiq
sudo install -m 0644 infra/ec2/Caddyfile /etc/caddy/Caddyfile
sudoedit /etc/caddy/Caddyfile
# Replace retailiq.example.com with your actual DNS name, then save.
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemctl enable --now caddy
sudo systemctl reload caddy
```

Caddy terminates HTTPS on the host and proxies to `127.0.0.1:3000`. It obtains and renews a public certificate and redirects HTTP to HTTPS. From your computer, check that `curl -I http://YOUR_DNS_NAME/` returns a redirect and `curl -fsS https://YOUR_DNS_NAME/api/v1/health/ready` returns `{"status":"ready"}`. [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)

For initial access, or if you prefer a private demo, skip Caddy and leave only the restricted SSH rule. From your computer, run `ssh -i "$KEY" -o ExitOnForwardFailure=yes -N -L 127.0.0.1:3001:127.0.0.1:3000 "ubuntu@$EC2_IP"` and open `http://127.0.0.1:3001`. The traffic to EC2 is encrypted by SSH. Press Ctrl+C in the tunnel terminal to close it.

## Restart, stop, or terminate

| Action | Steps |
|---|---|
| Restart RetailIQ | On EC2, run `cd ~/retailiq && make restart`. The command recreates the containers with the same database volume. Confirm health with the readiness URL. |
| Diagnose | Run `docker compose ps -a`, `docker compose logs --tail=100`, `sudo journalctl -u caddy -n 50`, `free -h`, and `df -h /`. |
| Pause AWS compute charges | In Mumbai, open **EC2 → Instances**, select `retailiq-demo`, and choose **Instance state → Stop instance**. EBS remains and continues billing. The auto-assigned public IPv4 is released. After **Start instance**, update the DNS `A` record and SSH address if changed. Docker and Caddy start at boot. If you previously ran `make down`, run `docker compose up --no-build -d --wait` from `~/retailiq`. |
| Remove the deployment | Copy any database backup you need off the instance. In **EC2 → Instances**, select `retailiq-demo`, choose **Actions → Instance settings → Change termination protection**, and disable it. Then choose **Instance state → Terminate (delete) instance**. With the configured delete-on-termination flag, this permanently removes the root EBS volume and database. |
| Check for leftover charges | In Mumbai, check **EC2 → Volumes**, **Snapshots**, and **Elastic IPs**. Release an Elastic IP only if you allocated it for RetailIQ and no longer need it. Keep any snapshot you deliberately want and account for its storage cost. Remove the demo DNS record when retiring the site. |

An optional stable Elastic IP avoids DNS updates after stops. It costs the same as an auto-assigned public IPv4 while running and continues billing while allocated and idle. The runbook defaults to an auto-assigned address. [EC2 stop and start](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html), [EC2 lifecycle and storage](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html), [public IPv4 pricing](https://aws.amazon.com/vpc/pricing/)

To export a backup before termination, run on EC2 from `~/retailiq`. Then download `retailiq.dump` via SCP and keep it somewhere private. The original historical demo can also be recreated from its committed bundle.

```bash
umask 077
docker compose exec -T postgres pg_dump -U retailiq_user -d retailiq -Fc > "$HOME/retailiq.dump"
docker compose exec -T postgres pg_restore -l < "$HOME/retailiq.dump" | head
```

## Estimated AWS cost

Rates checked November 29, 2026, in USD. The estimate assumes 730 running hours, one public IPv4 address, and default gp3 performance.

| Resource | Mumbai rate | Estimated monthly cost |
|---|---:|---:|
| Linux On-Demand `t4g.small` | $0.0112/hour | $8.18 |
| 20 GiB of gp3 | $0.0912 per GB-month | $1.82 |
| One public IPv4 address | $0.005/hour | $3.65 |
| **Total** | | **$13.65** |

The estimate excludes taxes, any snapshots, domain registration or DNS provider charges, and chargeable outbound transfer. No load balancer, NAT gateway, RDS, or paid certificate is required. [AWS Mumbai Linux compute rate](https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/Asia%20Pacific%20%28Mumbai%29/Linux/index.json), [AWS gp3 rates](https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ebs.json), [public IPv4 pricing](https://aws.amazon.com/vpc/pricing/), [EC2 data transfer pricing](https://aws.amazon.com/ec2/pricing/on-demand/)

AWS lists a separate `t4g.small` trial in Mumbai that can cover up to 750 aggregate instance hours per month through December 31, 2026 UTC. If those hours cover the instance, the estimate drops to **$5.47 per 730-hour month** for EBS and IPv4 before credits. Stopping for a full month with the auto-assigned IP released leaves about **$1.82** for the attached 20 GiB volume. [AWS T4g trial terms](https://aws.amazon.com/ec2/faqs/), [EC2 stop and start charges](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html)

Check the eligible services for your $159.82 promotional credit in **Billing → Credits**. Use January 14, 2027 as the confirmed expiration, and plan to stop or retire the deployment before then if you want to avoid charges beyond the credit window. A stopped instance still has an EBS charge. [AWS Free Tier and credit information](https://aws.amazon.com/free/free-tier-faqs/)
