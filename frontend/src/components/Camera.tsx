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

/**
 * La lecture par caméra utilise le détecteur de codes-barres du navigateur quand il existe (Chrome sur
 * Android). Ailleurs, sur iPhone notamment, un lecteur embarqué dans l'application prend le relais :
 * il n'est téléchargé qu'à la première ouverture de la caméra, depuis notre propre serveur.
 */
export function cameraDisponible(): boolean {
  return !!navigator.mediaDevices?.getUserMedia
}

let moteurPret: Promise<typeof import('zxing-wasm/reader')> | null = null

/** Charge le lecteur embarqué une seule fois, depuis notre propre serveur. */
function preparerMoteur() {
  moteurPret ??= Promise.all([import('zxing-wasm/reader'), import('zxing-wasm/reader/zxing_reader.wasm?url')]).then(
    ([lecteur, { default: moteur }]) => {
      lecteur.prepareZXingModule({
        overrides: { locateFile: (chemin: string, prefixe: string) => (chemin.endsWith('.wasm') ? moteur : prefixe + chemin) },
      })
      return lecteur
    },
  )
  moteurPret.catch(() => (moteurPret = null))
  return moteurPret
}

/**
 * Lit tous les codes-barres d'une photo : une planche d'étiquettes entière en une fois.
 * Rend les numéros triés, sans doublon : les planches sont imprimées dans l'ordre, le contrôle est plus simple.
 */
export async function lirePhoto(photo: Blob): Promise<string[]> {
  const { readBarcodes } = await preparerMoteur()
  const codes = await readBarcodes(photo, {
    formats: ['Code128', 'Code39', 'ITF', 'EAN-13', 'Codabar'],
    tryHarder: true,
    maxNumberOfSymbols: 255,
  })
  return [...new Set(codes.map((c) => c.text.trim()).filter(Boolean))].sort()
}

async function creerDetecteur(): Promise<Detecteur> {
  if (typeof window.BarcodeDetector === 'function') {
    try {
      return new window.BarcodeDetector({ formats: FORMATS })
    } catch {
      // format non pris en charge par ce navigateur : on passe au lecteur embarqué
    }
  }
  const { BarcodeDetector } = await import('barcode-detector/ponyfill')
  await preparerMoteur()
  return new BarcodeDetector({ formats: FORMATS as never }) as unknown as Detecteur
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

      let detecteur: Detecteur
      try {
        detecteur = await creerDetecteur()
      } catch {
        onErreur('Le lecteur de codes-barres n’a pas pu se charger. Vérifiez le réseau, ou saisissez le numéro à la main.')
        return
      }
      if (arrete) return
      const lire = async () => {
        if (arrete || !video.current) return
        try {
          const codes = await detecteur.detect(video.current)
          const code = codes[0]?.rawValue?.trim()
          // Tant que le même code reste devant l'objectif, il n'est signalé qu'une fois. Il faut l'avoir
          // perdu de vue 2 s pour qu'il compte de nouveau.
          if (code) {
            const nouveau = code !== dernier.code || Date.now() - dernier.instant > 2000
            dernier = { code, instant: Date.now() }
            if (nouveau) {
              navigator.vibrate?.(80)
              rappel.current(code)
            }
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

/** Réduit une photo avant l'envoi au serveur : quelques centaines de Ko au lieu de plusieurs Mo sur le réseau mobile. */
export async function reduirePhoto(photo: Blob, cote = 2000): Promise<Blob> {
  try {
    const image = await createImageBitmap(photo)
    const echelle = Math.min(1, cote / Math.max(image.width, image.height))
    const toile = document.createElement('canvas')
    toile.width = Math.round(image.width * echelle)
    toile.height = Math.round(image.height * echelle)
    toile.getContext('2d')!.drawImage(image, 0, 0, toile.width, toile.height)
    image.close()
    const reduite = await new Promise<Blob | null>((fini) => toile.toBlob(fini, 'image/jpeg', 0.85))
    return reduite ?? photo
  } catch {
    return photo
  }
}
