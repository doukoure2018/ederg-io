import { useState, type FormEvent } from 'react'
import { api, LIBELLE_ECART, messageErreur, type Recrutement } from '../api'
import Modale from './Modale'

const CONSEIL: Record<string, string> = {
  CARTE_INCONNUE:
    'Ce décodeur n’a jamais été saisi. S’il vient du stock présent chez le point de vente avant la mise en service, notez-le ici.',
  PDV_DIFFERENT:
    'Le décodeur est sorti du stock de son détenteur. Vérifiez s’il a été cédé d’un point de vente à l’autre.',
  PDV_INCONNU: 'Ajoutez ce point de vente à votre liste, puis réimportez le rapport pour recalculer.',
  ENCORE_EN_ENTREPOT:
    'Le stock n’a pas été modifié. Le transfert vers le point de vente n’a sans doute pas été enregistré.',
  DEJA_VENDU: 'Cette carte figurait déjà comme vendue dans un rapport précédent.',
  RETIRE: 'Ce décodeur avait été retiré du stock à la main.',
}

export default function TraiterEcart(props: { ecart: Recrutement; onFermer: () => void; onTraite: () => void }) {
  const { ecart } = props
  const [note, setNote] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      await api(`/api/ecarts/${ecart.id}/traiter`, { method: 'POST', body: { note } })
      props.onTraite()
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Marquer l’écart comme traité" onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <p>
          <strong>{LIBELLE_ECART[ecart.ecart ?? ''] ?? ecart.ecart}</strong> · carte <code>{ecart.numcarte}</code> ·{' '}
          {ecart.nomdist}
        </p>
        {ecart.ecart && CONSEIL[ecart.ecart] && <p className="muet">{CONSEIL[ecart.ecart]}</p>}
        <label className="champ">
          Explication
          <input
            value={note}
            onChange={(e) => setNote(e.target.value)}
            minLength={3}
            maxLength={255}
            required
            autoFocus
          />
          <span className="aide">L’écart quitte la liste « à traiter ». Le stock n’est pas modifié.</span>
        </label>
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" onClick={props.onFermer}>
            Annuler
          </button>
          <button className="bouton principal" disabled={envoi}>
            {envoi ? 'Enregistrement…' : 'Marquer comme traité'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
