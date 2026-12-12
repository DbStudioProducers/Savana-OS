#!/bin/bash
# Savana Lion - etapa 2: aplica os arquivos do projeto no sistema base e gera o savana-lion.iso
# Uso (root):  W=/work OUT=/caminho ./02-iso.sh
set -euo pipefail
W=${W:-/work}; R=$W/rootfs
HERE=$(cd "$(dirname "$0")/.." && pwd); OUT=${OUT:-$HERE/dist}; mkdir -p "$OUT"
echo ">> aplicando overlay"
rsync -a "$HERE/overlay/" "$R/"
# Ativar a inicialização de rede somente depois que o serviço do overlay existir.
mkdir -p "$R/etc/systemd/system/multi-user.target.wants"
ln -sfn /etc/systemd/system/savana-network-init.service "$R/etc/systemd/system/multi-user.target.wants/savana-network-init.service"
chmod +x "$R/usr/local/bin/savana-shell" "$R/usr/local/sbin/savana-install"
mkdir -p "$R/usr/share/savana/shell" "$R/usr/share/savana/ui"
if [ -f "$HERE/ui/index.html" ]; then cp "$HERE/ui/index.html" "$R/usr/share/savana/shell/index.html"; else cp "$(dirname "$HERE")/savana-lion-cmd.html" "$R/usr/share/savana/shell/index.html"; fi
if [ -f "$HERE/ui/control-panel.html" ]; then cp "$HERE/ui/control-panel.html" "$R/usr/share/savana/shell/control-panel.html"; fi
KVER=$(ls "$R/lib/modules" | sort -V | tail -1)
mkdir -p "$W/iso/boot/grub" "$W/iso/casper"
cp "$R/boot/vmlinuz-$KVER" "$W/iso/casper/vmlinuz"; cp "$R/boot/initrd.img-$KVER" "$W/iso/casper/initrd"
echo ">> squashfs (demora)"
rm -f "$W/iso/casper/filesystem.squashfs"
mksquashfs "$R" "$W/iso/casper/filesystem.squashfs" -comp zstd -Xcompression-level 8 -b 256K -noappend -quiet -no-progress \
  -wildcards -e 'boot/vmlinuz*' 'boot/initrd.img*' 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/cache/apt/*' 'root/*.sh' 'mnt/*'
cat > "$W/iso/boot/grub/grub.cfg" <<'EOT'
set default=0
set timeout=0
insmod all_video
set gfxpayload=keep
menuentry "Savana Lion" {
    linux /casper/vmlinuz boot=casper quiet splash loglevel=3 ---
    initrd /casper/initrd
}
menuentry "Savana Lion (modo seguro)" {
    linux /casper/vmlinuz boot=casper nomodeset ---
    initrd /casper/initrd
}
EOT
echo ">> imagem ISO"
rm -f "$OUT/savana-lion.iso"
grub-mkrescue -volid SAVANA_LION -o "$OUT/savana-lion.iso" "$W/iso" 2>&1 | tail -1
(cd "$OUT" && sha256sum savana-lion.iso > savana-lion.iso.sha256)
ls -la "$OUT/savana-lion.iso"; echo ISO_OK
