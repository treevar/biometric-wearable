import { useEffect, useState } from 'react'

const PhoneFrame = ({ children }) => {
  return (
    <div style={styles.phoneWrapper}>
      {/* PNG Frame */}
      <img
        src="/Assets/iPhone_Emulator_nb.png"
        alt="Phone Frame"
        style={styles.frameImage}
      />

      {/* UI Container */}
      <div style={styles.uiContainer}>
        {children}
      </div>
    </div>
  )
}

const styles = {
  phoneWrapper: {
    position: 'relative',
    width: 400,          // preview size
    aspectRatio: '1 / 1',
    margin: '0 auto',
  },

  frameImage: {
    position: 'absolute',
    inset: 0,
    width: '100%',
    height: '100%',
    objectFit: 'contain',
    pointerEvents: 'none',
    zIndex: 1,
  },

  uiContainer: {
    position: 'absolute',
    left: '30.16%',
    top: '5.92%',
    width: '39.64%',
    height: '83.84%',
    overflow: 'hidden',
    zIndex: 2,
  },
}

export default PhoneFrame