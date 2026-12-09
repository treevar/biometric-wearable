# Biometric Wearable PWA Starter

A minimal React + Vite Progressive Web App starter with automatic desktop/mobile view switching.

## USB step showcase

Use desktop Chrome or Edge on localhost or HTTPS with the wrist board connected
by USB. This demo is for the board with motion sensor identity `0x74`, SDA GPIO6
and SCL GPIO7. Counts are live session estimates. They are kept in the page
and have no cloud or daily-history persistence.

From the repository root, substitute your port for `COM4` and copy the two
showcase files. These files leave the startup scripts in place.

```powershell
mpremote connect list
mpremote connect COM4 fs cp micro/src/lib/stepcounter.py :stepcounter.py
mpremote connect COM4 fs cp micro/src/test/steps_showcase.py :steps_showcase.py
```

Close any serial monitor. On the Today screen choose **Start USB steps** and
select the board's port. This pauses the normal firmware run and starts an
80-second showcase session. Stand still for the first few seconds, then walk
with a normal arm swing. The watch sends its total whenever it confirms new
steps and sends the final count at the end. The first update in a walking bout
can include multiple steps because the detector confirms the bout before adding
them. Reset the watch after the showcase to resume its normal startup flow.

## Prerequisites

**Node.js 18+ is required**. Download and install from [nodejs.org](https://nodejs.org/) if needed.

Verify installation:
```bash
node --version
npm --version
```

## Quick Start

### Windows (Recommended)

Double-click `run.bat` - it will automatically check for Node.js, install dependencies, and start the dev server.

Or manually run in PowerShell/CMD:
```bash
npm install
npm run dev
```

Then open http://localhost:3001/ in your browser.

### macOS / Linux

```bash
npm install
npm run dev
```

Open http://localhost:3001/ in your browser.

---

## Features

- **Automatic Device Detection**: Below 768px = mobile view, above = wrapped in phone frame
- **Progressive Web App**: Service worker ready for offline capability
- **Easy Screen Switching**: Drop components into `/src/screens/` to change views
- **Fake Dashboard**: SVG graph with sensor tiles (hearts, steps, calories)

---

## Folder Structure

```
BiometricWearable/
├── index.html                 # Entry HTML with manifest & SW registration
├── manifest.json              # PWA manifest
├── public/
│   └── sw.js                  # Minimal service worker (logs, no fetch interception)
├── src/
│   ├── main.jsx               # React mount point
│   ├── App.jsx                # Desktop/mobile detection & routing
│   ├── activeScreen.js        # ← Import here to switch screens!
│   ├── pages/
│   │   └── Dashboard.jsx      # Default dashboard with fake sensors
│   ├── components/
│   │   └── PhoneFrame.jsx     # Phone-shaped frame wrapper
│   └── screens/               # ← Drop your app screens here!
├── package.json
└── vite.config.js
```

---

## How to Switch Screens

1. **Create a new screen** in `/src/screens/`:
   ```jsx
   // src/screens/Profile.jsx
   import { useState } from 'react'

   function Profile() {
     return (
       <div style={{ padding: '20px', backgroundColor: '#f0f9ff' }}>
         <h1>User Profile</h1>
         <p>Welcome back!</p>
       </div>
     )
   }

   export default Profile
   ```

2. **Import it in `src/activeScreen.js`**:
   ```jsx
   import Profile from './screens/Profile'

   export default Profile
   ```

3. **Hot reload kicks in** - see your new screen instantly!

---

## How to Use This as a Phone App Visualizer

### For Developers Building Mobile Apps

Use this tool to visualize how your React mobile app looks when wrapped in a phone frame:

1. **Develop your mobile-first app** in `/src/screens/`
2. **Test responsive breakpoints** by resizing browser window
   - **< 768px**: Full-screen mobile view (what the native app looks like)
   - **> 768px**: Phone frame wrapper (see how it looks in a device preview)

### Design Workflow

1. Build your mobile UI components normally
2. Toggle desktop mode to see them inside the phone frame
3. Verify spacing, layouts, and component sizes
4. Switch back to mobile view for detailed inspection

The PhoneFrame provides visual boundaries with:
- Notched top bar (iPhone-style)
- Rounded corners
- Device-like dimensions within viewport

---

## Dashboard Breakdown

The default `src/pages/Dashboard.jsx` includes:

- **Fake Activity Graph**: SVG polyline showing activity over time
- **Sensor Tiles**:
  - Heart Rate: `<span class="value">72</span>` bpm
  - Steps: `<span class="value">4,832</span>` steps
  - Calories: `<span class="value">485</span>` kcal

---

## PWA Features

- **Install to Home Screen**: Works on mobile browsers (Chrome, Safari)
- **Offline Support**: Minimal service worker caches critical assets
- **Manifest**: Defined in `manifest.json` with theme colors and icons

---

## Development Commands

```bash
npm run dev      # Start dev server at http://localhost:3001/
npm run build    # Build for production (outputs to dist/)
npm run preview  # Preview production build locally
```

---

## Service Worker Notes

The service worker:
- ✅ Installs and activates
- ✅ Logs to console
- ❌ Does NOT intercept fetch requests (prevents caching issues)
- ❌ No aggressive caching (minimal, safe PWA)

To disable SW for testing: Open DevTools → Application → Service Workers → Unregister.

---

## Tips

- **Add new screens**: Just create files in `/src/screens/` and import them
- **Toggle view mode**: Drag browser resize handle to see both layouts
- **Console output**: Check console for service worker lifecycle events
- **Production builds**: Run `npm run build` then copy `dist/` to your hosting provider
