import { useAuth } from '../auth'
import ChoixPin from '../components/ChoixPin'

/** Proposé juste après une connexion par mot de passe, sur un appareil qui n'a pas encore de code. */
export default function CreerPin() {
  const { creerPin, passerPin, utilisateur } = useAuth()
  return (
    <div className="plein-ecran">
      <div className="carte carte-etroite carte-pin">
        <h1>Entrer plus vite la prochaine fois</h1>
        <p className="muet">
          {utilisateur?.nom}, créez un code PIN pour cet appareil. Il remplacera votre mot de passe ici ; sur un autre
          téléphone ou ordinateur, le mot de passe restera demandé.
        </p>
        <ChoixPin onChoisi={(pin) => creerPin(pin)} />
        <button type="button" className="lien" onClick={passerPin}>
          Plus tard
        </button>
      </div>
    </div>
  )
}
