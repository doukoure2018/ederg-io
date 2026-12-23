import { useEffect, useState, type FormEvent } from 'react'
import { messageErreur } from '../api'
import { useAuth } from '../auth'
import PavePin, { LONGUEUR_PIN } from '../components/PavePin'

export default function Connexion() {
  const { connecter, connecterPin, oublierPin, pin } = useAuth()
  const [parMotDePasse, setParMotDePasse] = useState(false)
  const [identifiant, setIdentifiant] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  // Le quatrième chiffre envoie le code, sans bouton à toucher.
  useEffect(() => {
    if (code.length !== LONGUEUR_PIN || envoi) return
    setEnvoi(true)
    setErreur('')
    connecterPin(code).catch((err) => {
      setErreur(messageErreur(err))
      setCode('')
      setEnvoi(false)
    })
  }, [code, envoi, connecterPin])

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      await connecter(identifiant, motDePasse)
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  const entete = (
    <div className="marque marque-grande">
      <img src="/icone.svg" alt="" width="40" height="40" />
      EDERG Stock
    </div>
  )

  if (pin && !parMotDePasse) {
    return (
      <div className="plein-ecran">
        <div className="carte carte-etroite carte-pin">
          {entete}
          <h1>Bonjour, {pin.nom}</h1>
          <p className="muet">Saisissez votre code PIN.</p>
          <PavePin valeur={code} onChange={setCode} inactif={envoi} libelle="Code PIN" />
          <p className={erreur ? 'alerte' : 'muet petit-texte'} role={erreur ? 'alert' : undefined} aria-live="polite">
            {erreur || (envoi ? 'Vérification…' : '\u00a0')}
          </p>
          <div className="pin-liens">
            <button type="button" className="lien" onClick={() => { setErreur(''); setIdentifiant(pin.identifiant); setParMotDePasse(true) }}>
              Utiliser mon mot de passe
            </button>
            <button type="button" className="lien" onClick={() => { setErreur(''); oublierPin() }}>
              Ce n’est pas moi
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="plein-ecran">
      <form className="carte carte-etroite" onSubmit={soumettre}>
        {entete}
        <p className="muet">Suivi du stock de décodeurs</p>

        <label className="champ">
          Identifiant
          <input
            value={identifiant}
            onChange={(e) => setIdentifiant(e.target.value)}
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            autoFocus
            required
          />
        </label>
        <label className="champ">
          Mot de passe
          <input
            type="password"
            value={motDePasse}
            onChange={(e) => setMotDePasse(e.target.value)}
            autoComplete="current-password"
            required
          />
        </label>

        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <button className="bouton principal large" disabled={envoi}>
          {envoi ? 'Connexion…' : 'Se connecter'}
        </button>
        {pin ? (
          <button type="button" className="lien" onClick={() => { setErreur(''); setParMotDePasse(false) }}>
            Revenir au code PIN
          </button>
        ) : (
          <p className="muet petit-texte">
            Après cette connexion, vous pourrez créer un code PIN à 4 chiffres pour entrer plus vite sur cet appareil.
            Mot de passe oublié ? Demandez à votre administrateur de le réinitialiser.
          </p>
        )}
      </form>
    </div>
  )
}
