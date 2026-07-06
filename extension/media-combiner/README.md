# Media Combiner Extension

Chrome/Edge Manifest V3 extension for grabbing page media and recording tab audio.

## Install

1. Open `chrome://extensions` or `edge://extensions`.
2. Enable Developer mode.
3. Click "Load unpacked".
4. Select this folder:

   `C:\Users\crsd\Documents\Расшифровка музыки\extension\media-combiner`

## Use

- Right-click an image, audio, video, or link and choose a Media Combiner action.
- Click the extension icon and choose "Pick element", then click a page element.
- The picker shows found URLs with:
  - `Download`
  - `Copy URL`
  - `Copy CLI`
- For lossless local capture, run the bridge once:

  ```powershell
  media-combiner-bridge
  ```

- Click `Probe FLAC` to record an 8 second loopback probe.
- Click `Start FLAC`, then `Stop FLAC` to save a full FLAC capture.
- `Probe WebM` / `Start WebM` record the active tab through Chrome `tabCapture`.

Downloads go through the browser into the `media-combiner` downloads folder.
`Copy CLI` creates a command for the local project:

```powershell
media-combiner download "https://cdn.example.com/file.webp" -o raw
```

For sites that do not expose a stable CDN URL, the FLAC bridge writes the local
Windows audio output through Python. This depends on the player/browser/system
output volume because it captures the mixed output device.
