#!/bin/bash
# Savana Lion - etapa 1: cria o sistema base (Ubuntu 24.04 + kernel + Wine + ambiente gráfico).
# Uso (como root):  W=/work ./01-base.sh      (demora; baixa ~1,5 GB)
set -euo pipefail
W=${W:-/work}; R=$W/rootfs
HERE=$(cd "$(dirname "$0")/.." && pwd)          # pasta savana-project
export DEBIAN_FRONTEND=noninteractive

echo ">> ferramentas do host"
apt-get update -qq
apt-get install -y -qq --no-install-recommends debootstrap squashfs-tools xorriso grub-pc-bin grub-efi-amd64-bin grub-common grub2-common \
    mtools ca-certificates rsync
mkdir -p "$W"

echo ">> debootstrap"
[ -f "$R/etc/os-release" ] || debootstrap --variant=minbase --arch=amd64 \
    --include=ca-certificates,systemd-sysv,dbus noble "$R" http://archive.ubuntu.com/ubuntu

mnt(){ for m in dev dev/pts proc sys run; do mountpoint -q "$R/$m" || mount --bind "/$m" "$R/$m"; done; cp /etc/resolv.conf "$R/etc/resolv.conf"; }
umn(){ for m in run sys proc dev/pts dev; do umount -l "$R/$m" 2>/dev/null || true; done; }
trap umn EXIT
mnt

cat > "$R/etc/apt/sources.list" <<'EOF'
deb http://archive.ubuntu.com/ubuntu noble main universe
deb http://archive.ubuntu.com/ubuntu noble-updates main universe
deb http://security.ubuntu.com/ubuntu noble-security main universe
EOF
echo savana-lion > "$R/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 savana-lion\n' > "$R/etc/hosts"

echo ">> pacotes"
cat > "$R/root/pkgs.sh" <<'EOS'
set -e
export DEBIAN_FRONTEND=noninteractive LC_ALL=C
dpkg --add-architecture i386
apt-get update -qq
apt-get install -y -qq --no-install-recommends linux-image-generic initramfs-tools casper plymouth locales sudo kmod udev \
    less nano iproute2 iputils-ping curl ca-certificates tzdata kbd \
    libpam-systemd dbus-user-session polkitd udisks2 network-manager wpasupplicant \
    cage xwayland wlr-randr python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libgl1-mesa-dri libegl1 libgbm1 \
    linux-firmware firmware-sof-signed alsa-utils pipewire-bin pipewire-audio pipewire-pulse wireplumber pavucontrol \
    fonts-dejavu-core fonts-liberation fonts-inter fontconfig \
    usbutils pciutils gvfs-backends gvfs-fuse mtp-tools libimobiledevice-utils ifuse usbmuxd \
    ntfs-3g exfatprogs dosfstools e2fsprogs rsync parted gdisk grub-pc-bin grub-efi-amd64-bin grub-common grub2-common \
    wine wine64 libwine
apt-get update -qq; apt-get install -y -qq --no-install-recommends wine32:i386 libwine:i386 || echo "AVISO: sem suporte a programas Windows de 32 bits"
echo PKGS_OK
EOS
chroot "$R" /bin/bash /root/pkgs.sh

echo ">> configuração"
mkdir -p "$R/usr/share/plymouth/themes"
rm -rf "$R/usr/share/plymouth/themes/savana"; cp -r "$HERE/plymouth/savana" "$R/usr/share/plymouth/themes/savana"
cat > "$R/root/cfg.sh" <<'EOS'
set -e
export DEBIAN_FRONTEND=noninteractive LC_ALL=C
sed -i 's/^# *pt_BR.UTF-8/pt_BR.UTF-8/' /etc/locale.gen; grep -q '^pt_BR.UTF-8' /etc/locale.gen || echo 'pt_BR.UTF-8 UTF-8' >> /etc/locale.gen
locale-gen >/dev/null; update-locale LANG=pt_BR.UTF-8
ln -sf /usr/share/zoneinfo/America/Sao_Paulo /etc/localtime; echo America/Sao_Paulo > /etc/timezone
printf 'XKBMODEL="abnt2"\nXKBLAYOUT="br"\nXKBVARIANT=""\nXKBOPTIONS=""\nBACKSPACE="guess"\n' > /etc/default/keyboard
id savana >/dev/null 2>&1 || useradd -m -u 1000 -s /bin/bash -G sudo,adm,cdrom,plugdev,video,audio,input,render,netdev savana
passwd -d savana >/dev/null
echo 'savana ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/savana; chmod 440 /etc/sudoers.d/savana
printf 'export USERNAME="savana"\nexport USERFULLNAME="Savana"\nexport HOST="savana-lion"\nexport BUILD_SYSTEM="Ubuntu"\nexport FLAVOUR="Savana"\n' > /etc/casper.conf
mkdir -p /etc/systemd/system/getty@tty1.service.d
printf '[Service]\nExecStart=\nExecStart=-/sbin/agetty --autologin savana --noclear %%I $TERM\n' > /etc/systemd/system/getty@tty1.service.d/autologin.conf
systemctl enable NetworkManager >/dev/null 2>&1 || true
systemctl mask apt-daily.timer apt-daily-upgrade.timer motd-news.timer >/dev/null 2>&1 || true
mkdir -p /etc/plymouth; printf '[Daemon]\nTheme=savana\nShowDelay=0\n' > /etc/plymouth/plymouthd.conf
ln -sf /usr/share/plymouth/themes/savana/savana.plymouth /usr/share/plymouth/themes/default.plymouth
update-initramfs -u -k all
# Preservar firmwares para ampliar compatibilidade com Wi-Fi, GPU, áudio e dispositivos móveis.
# A limpeza limita-se à documentação; os blobs de firmware permanecem no sistema.
rm -rf /usr/share/doc/* /usr/share/man/* /usr/share/info/* 2>/dev/null || true
apt-get clean; rm -rf /var/lib/apt/lists/*
echo CFG_OK
EOS
chroot "$R" /bin/bash /root/cfg.sh
echo BASE_OK
