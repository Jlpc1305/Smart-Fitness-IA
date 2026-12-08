// Control de la cámara del navegador. Separado de React para poder probar la
// liberación de pistas sin montar componentes.

export async function openCamera({ facingMode = 'user', audio = false } = {}) {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    throw new Error('Este navegador no permite acceder a la cámara.')
  }

  const video = facingMode ? { facingMode: { ideal: facingMode } } : true
  return navigator.mediaDevices.getUserMedia({ video, audio })
}

/**
 * Detiene todas las pistas y desvincula el stream del video.
 * Es idempotente: puede llamarse al detener, al salir o tras un error.
 */
export function stopStream(stream, video = null) {
  if (stream?.getTracks) {
    stream.getTracks().forEach((track) => {
      try {
        track.stop()
      } catch {
        // Una pista ya detenida no debe romper la limpieza del resto.
      }
    })
  }
  if (video && 'srcObject' in video) {
    try {
      video.srcObject = null
    } catch {
      // Algunos navegadores de prueba no permiten reasignar srcObject.
    }
  }
}
