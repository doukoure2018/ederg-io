import { useState, type FormEvent } from 'react'
import { messageErreur } from '../api'
import { useAuth } from '../auth'

export default function Connexion() {
  const { connecter } = useAuth()
  const [identifiant, setIdentifiant] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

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

  return (
    <div className="plein-ecran">
      <form className="carte carte-etroite" onSubmit={soumettre}>
        <div className="marque marque-grande">
          <img src="/icone.svg" alt="" width="40" height="40" />
          EDERG Stock
        </div>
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
        <p className="muet petit-texte">
          Mot de passe oublié ? Demandez à votre administrateur de le réinitialiser.
        </p>
      </form>
    </div>
  )
}
