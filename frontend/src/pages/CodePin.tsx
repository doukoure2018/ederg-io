import { useState } from 'react'
import { useAuth } from '../auth'
import ChoixPin from '../components/ChoixPin'

export default function CodePin() {
  const { pin, creerPin, oublierPin } = useAuth()
  const [motDePasse, setMotDePasse] = useState('')
  const [saisie, setSaisie] = useState(false)
  const [message, setMessage] = useState('')

  return (
    <>
      <h1>Code PIN</h1>
      {message && (
        <p className="succes" role="status">
          {message}
        </p>
      )}
      <section className="carte carte-etroite carte-pin">
        <h2>{pin ? 'Un code PIN est actif sur cet appareil' : 'Aucun code PIN sur cet appareil'}</h2>
        <p className="muet">
          Le code PIN ouvre votre compte sur cet appareil seulement, sans mot de passe. Après 5 codes faux, il est
          supprimé et le mot de passe est redemandé. Changer de mot de passe supprime aussi le code.
        </p>
        {!saisie ? (
          <>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                setMessage('')
                setSaisie(true)
              }}
            >
              <label className="champ">
                Votre mot de passe
                <input type="password" value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)} autoComplete="current-password" required />
                <span className="aide">Il est demandé pour créer ou changer le code.</span>
              </label>
              <button className="bouton principal large">{pin ? 'Changer le code PIN' : 'Créer un code PIN'}</button>
            </form>
            {pin && (
              <button
                type="button"
                className="lien"
                onClick={async () => {
                  await oublierPin()
                  setMessage('Code PIN supprimé de cet appareil.')
                }}
              >
                Supprimer le code PIN de cet appareil
              </button>
            )}
          </>
        ) : (
          <>
            <ChoixPin
              onChoisi={async (code) => {
                try {
                  await creerPin(code, motDePasse)
                  setMessage('Code PIN enregistré. Il vous sera demandé à la prochaine ouverture.')
                  setMotDePasse('')
                } finally {
                  setSaisie(false)
                }
              }}
            />
            <button type="button" className="lien" onClick={() => setSaisie(false)}>
              Annuler
            </button>
          </>
        )}
      </section>
    </>
  )
}
