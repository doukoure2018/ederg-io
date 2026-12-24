import { useState, type FormEvent } from 'react'
import { messageErreur } from '../api'
import { useAuth } from '../auth'

/** Changement de mot de passe : imposé à la première connexion, libre ensuite. */
export default function MotDePasse({ impose = false }: { impose?: boolean }) {
  const { changerMotDePasse, deconnecter } = useAuth()
  const [ancien, setAncien] = useState('')
  const [nouveau, setNouveau] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [erreur, setErreur] = useState('')
  const [fait, setFait] = useState(false)
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setFait(false)
    if (nouveau !== confirmation) {
      setErreur('Les deux saisies du nouveau mot de passe ne correspondent pas.')
      return
    }
    setEnvoi(true)
    try {
      await changerMotDePasse(ancien, nouveau)
      setAncien('')
      setNouveau('')
      setConfirmation('')
      setFait(true)
    } catch (err) {
      setErreur(messageErreur(err))
    } finally {
      setEnvoi(false)
    }
  }

  const formulaire = (
    <form className="carte carte-etroite" onSubmit={soumettre}>
      <h1>{impose ? 'Choisissez votre mot de passe' : 'Changer mon mot de passe'}</h1>
      <p className="muet">
        {impose
          ? 'Vous vous êtes connecté avec un code temporaire. Choisissez votre propre mot de passe pour accéder à l’application.'
          : 'Vos autres appareils seront déconnectés.'}
      </p>

      <label className="champ">
        {impose ? 'Code temporaire (6 chiffres)' : 'Mot de passe actuel'}
        <input
          type="password"
          inputMode={impose ? 'numeric' : undefined}
          value={ancien}
          onChange={(e) => setAncien(e.target.value)}
          autoComplete="current-password"
          autoFocus
          required
        />
      </label>
      <label className="champ">
        Nouveau mot de passe
        <input
          type="password"
          value={nouveau}
          onChange={(e) => setNouveau(e.target.value)}
          autoComplete="new-password"
          minLength={8}
          required
        />
        <span className="aide">8 caractères au minimum.</span>
      </label>
      <label className="champ">
        Confirmer le nouveau mot de passe
        <input
          type="password"
          value={confirmation}
          onChange={(e) => setConfirmation(e.target.value)}
          autoComplete="new-password"
          minLength={8}
          required
        />
      </label>

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}
      {fait && (
        <p className="succes" role="status">
          Mot de passe modifié.
        </p>
      )}
      <button className="bouton principal large" disabled={envoi}>
        {envoi ? 'Enregistrement…' : 'Enregistrer'}
      </button>
      {impose && (
        <button type="button" className="bouton discret large" onClick={deconnecter}>
          Se déconnecter
        </button>
      )}
    </form>
  )

  return impose ? <div className="plein-ecran">{formulaire}</div> : formulaire
}
