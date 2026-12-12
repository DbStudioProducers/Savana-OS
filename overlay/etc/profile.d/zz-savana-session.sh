# Savana Lion: inicia a interface gráfica automaticamente no tty1 (e a reinicia se ela fechar)
if [ -z "$WAYLAND_DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ] && [ "$(id -un)" = "savana" ]; then
  export LANG=pt_BR.UTF-8 XKB_DEFAULT_LAYOUT=br XKB_DEFAULT_MODEL=abnt2
  export WLR_NO_HARDWARE_CURSORS=1 GDK_BACKEND=wayland NO_AT_BRIDGE=1
  unset WLR_RENDERER LIBGL_ALWAYS_SOFTWARE GALLIUM_DRIVER WEBKIT_DISABLE_COMPOSITING_MODE WEBKIT_DISABLE_DMABUF_RENDERER
  T=$(sed -n 's/.*savana.testnav=\\([^ ]*\\).*/\\1/p' /proc/cmdline); [ -n "$T" ] && export SAVANA_TEST_NAV="$T"
  while true; do
    cage -s -- /usr/local/bin/savana-shell >> "$HOME/cage.log" 2>&1
    RC=$?
    if [ "$RC" -ne 0 ]; then
      # Compatibilidade: usar renderização por software somente se o caminho acelerado falhar.
      export WLR_RENDERER=pixman LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
      export WEBKIT_DISABLE_COMPOSITING_MODE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1
      cage -s -- /usr/local/bin/savana-shell >> "$HOME/cage.log" 2>&1
    fi
    sleep 2
  done
fi
