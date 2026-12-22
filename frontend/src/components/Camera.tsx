import { useEffect, useRef, useState } from 'react'

interface Detecteur {
  detect: (source: HTMLVideoElement) => Promise<{ rawValue: string }[]>
}

declare global {
  interface Window {
    BarcodeDetector?: new (options?: { formats?: string[] }) => Detecteur
  }
}

const FORMATS = ['code_128', 'code_39', 'ean_13', 'itf', 'codabar', 'qr_code', 'data_matrix']

/** La lecture par caméra repose sur le détecteur de codes-barres du navigateur (Chrome sur Android). */
export function cameraDisponible(): boolean {
  return typeof window.BarcodeDetector === 'function' && !!navigator.mediaDevices?.getUserMedia
}

/** Affiche la caméra arrière et appelle `onCode` à chaque code-barres lu. */
export default function Camera({ onCode, onErreur }: { onCode: (code: string) => void; onErreur: (message: string) => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const rappel = useRef(onCode)
  rappel.current = onCode
  const [pret, setPret] = useState(false)

  useEffect(() => {
    let flux: MediaStream | null = null
    let minuterie = 0
    let arrete = false
    let dernier = { code: '', instant: 0 }

    async function demarrer() {
      try {
        flux = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
      } catch {
        onErreur('Caméra inaccessible. Autorisez la caméra pour ce site, ou saisissez le numéro à la main.')
        return
      }
      if (arrete || !video.current) {
        flux.getTracks().forEach((piste) => piste.stop())
        return
      }
      video.current.srcObject = flux
      await video.current.play().catch(() => {})
      setPret(true)

      const detecteur = new window.BarcodeDetector!({ formats: FORMATS })
      const lire = async () => {
        if (arrete || !video.current) return
        try {
          const codes = await detecteur.detect(video.current)
          const code = codes[0]?.rawValue?.trim()
          // Le même code reste devant l'objectif plusieurs images : on ne le signale qu'une fois toutes les 3 s.
          if (code && (code !== dernier.code || Date.now() - dernier.instant > 3000)) {
            dernier = { code, instant: Date.now() }
            navigator.vibrate?.(80)
            rappel.current(code)
          }
        } catch {
          // image illisible : on réessaie à la suivante
        }
        minuterie = window.setTimeout(lire, 250)
      }
      lire()
    }

    demarrer()
    return () => {
      arrete = true
      window.clearTimeout(minuterie)
      flux?.getTracks().forEach((piste) => piste.stop())
    }
  }, [onErreur])

  return (
    <div className="camera">
      <video ref={video} playsInline muted aria-label="Caméra : visez le code-barres du décodeur" />
      {!pret && <p className="muet" style={{ padding: '1rem', margin: 0 }}>Ouverture de la caméra…</p>}
    </div>
  )
}
