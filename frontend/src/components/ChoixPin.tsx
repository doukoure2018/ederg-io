import { useEffect, useState } from 'react'
import PavePin, { LONGUEUR_PIN } from './PavePin'

const FACILES = ['1234', '4321', '0123']

/** Choix d'un code en deux temps : on le saisit, puis on le confirme. */
export default function ChoixPin(props: { onChoisi: (pin: string) => Promise<void>; inactif?: boolean }) {
  const [premier, setPremier] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const { onChoisi } = props

  useEffect(() => {
    if (code.length !== LONGUEUR_PIN || envoi) return
    if (premier === null) {
      if (new Set(code).size === 1 || FACILES.includes(code)) {
        setErreur('Ce code est trop facile à deviner. Choisissez-en un autre.')
      } else {
        setErreur('')
        setPremier(code)
      }
      setCode('')
      return
    }
    if (code !== premier) {
      setErreur('Les deux codes sont différents. Recommencez.')
      setPremier(null)
      setCode('')
      return
    }
    setEnvoi(true)
    setErreur('')
    onChoisi(code).catch((e) => {
      setErreur(e instanceof Error ? e.message : 'Une erreur est survenue. Réessayez.')
      setPremier(null)
      setCode('')
      setEnvoi(false)
    })
  }, [code, premier, envoi, onChoisi])

  return (
    <>
      <p>
        <strong>{premier === null ? 'Choisissez un code à 4 chiffres' : 'Saisissez-le une seconde fois'}</strong>
      </p>
      <PavePin valeur={code} onChange={setCode} inactif={envoi || props.inactif} libelle={premier === null ? 'Nouveau code' : 'Confirmation'} />
      <p className={erreur ? 'alerte' : 'muet petit-texte'} role={erreur ? 'alert' : undefined} aria-live="polite">
        {erreur || (envoi ? 'Enregistrement…' : '\u00a0')}
      </p>
    </>
  )
}
