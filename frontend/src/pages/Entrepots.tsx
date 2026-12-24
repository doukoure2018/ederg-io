import { useGere } from '../auth'
import Pagine from '../components/Pagination'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, formatNombre, messageErreur, type Entrepot } from '../api'
import StockParType from '../components/StockParType'
import Modale from '../components/Modale'

export default function Entrepots() {
  const gere = useGere()
  const [liste, setListe] = useState<Entrepot[] | null>(null)
  const [erreur, setErreur] = useState('')
  const [edition, setEdition] = useState<Entrepot | 'nouveau' | null>(null)

  const charger = useCallback(async () => {
    try {
      setListe(await api<Entrepot[]>('/api/entrepots'))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [])

  useEffect(() => {
    charger()
  }, [charger])

  const total = (liste ?? []).reduce((somme, e) => somme + e.en_stock + e.reserves, 0)

  return (
    <>
      <div className="titre-page">
        <h1>Entrepôts</h1>
        {gere && (
          <button className="bouton principal" onClick={() => setEdition('nouveau')}>
            Nouvel entrepôt
          </button>
        )}
      </div>

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}
      {liste === null && !erreur && <p className="muet">Chargement…</p>}

      {liste !== null && liste.length === 0 && (
        <div className="carte">
          <h2>Aucun entrepôt pour l’instant</h2>
          <p>{gere ? 'Créez un premier entrepôt, puis saisissez-y le nombre de décodeurs reçus.' : 'La logistique n’a pas encore créé d’entrepôt.'}</p>
          <button className="bouton principal" onClick={() => setEdition('nouveau')}>
            Créer un entrepôt
          </button>
        </div>
      )}

      {liste !== null && liste.length > 0 && (
        <>
          <p className="muet">
            {formatNombre.format(total)} décodeur{total > 1 ? 's' : ''} dans {liste.length} entrepôt
            {liste.length > 1 ? 's' : ''}
          </p>
          <Pagine lignes={liste}>
{(lignesPage) => (
<div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Entrepôt</th>
                  <th>Localité</th>
                  <th className="nombre">Disponibles</th>
                  <th className="nombre">Réservés</th>
                  <th>État</th>
                  <th>
                    <span className="sr">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {lignesPage.map((e) => (
                  <tr key={e.id} className={e.actif ? '' : 'inactif'}>
                    <td data-libelle="Nom">
                      <Link to={`/entrepots/${e.id}`}>{e.nom}</Link>
                    </td>
                    <td data-libelle="Localité">{e.localite ?? '—'}</td>
                    <td data-libelle="Disponibles" className="nombre">
                      {formatNombre.format(e.en_stock)}
                      <div className="petit-texte">
                        <StockParType quantites={{ SAT: e.par_type.SAT.en_stock, TNT: e.par_type.TNT.en_stock, NU: e.par_type.NU.en_stock }} />
                      </div>
                    </td>
                    <td data-libelle="Réservés" className="nombre">
                      {formatNombre.format(e.reserves)}
                    </td>
                    <td data-libelle="État">
                      <span className={e.actif ? 'pastille vert' : 'pastille gris'}>
                        {e.actif ? 'Actif' : 'Désactivé'}
                      </span>
                    </td>
                    <td className="actions">
                      <Link to={`/entrepots/${e.id}`} className="bouton discret petit">
                        Voir le stock
                      </Link>
                      {gere && (
                        <button className="bouton discret petit" onClick={() => setEdition(e)}>
                          Modifier
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
)}
</Pagine>
        </>
      )}

      {edition && (
        <FormulaireEntrepot
          entrepot={edition === 'nouveau' ? undefined : edition}
          onFermer={() => setEdition(null)}
          onEnregistre={() => {
            setEdition(null)
            charger()
          }}
        />
      )}
    </>
  )
}

function FormulaireEntrepot(props: { entrepot?: Entrepot; onFermer: () => void; onEnregistre: () => void }) {
  const { entrepot } = props
  const [nom, setNom] = useState(entrepot?.nom ?? '')
  const [localite, setLocalite] = useState(entrepot?.localite ?? '')
  const [actif, setActif] = useState(entrepot?.actif ?? true)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      if (entrepot) {
        await api(`/api/entrepots/${entrepot.id}`, {
          method: 'PATCH',
          body: { nom, localite: localite || null, actif },
        })
      } else {
        await api('/api/entrepots', { method: 'POST', body: { nom, localite: localite || null } })
      }
      props.onEnregistre()
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={entrepot ? 'Modifier l’entrepôt' : 'Nouvel entrepôt'} onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <label className="champ">
          Nom
          <input value={nom} onChange={(e) => setNom(e.target.value)} minLength={2} maxLength={120} required autoFocus />
        </label>
        <label className="champ">
          Localité (facultatif)
          <input value={localite} onChange={(e) => setLocalite(e.target.value)} maxLength={80} />
        </label>
        {entrepot && (
          <label className="case">
            <input type="checkbox" checked={actif} onChange={(e) => setActif(e.target.checked)} />
            Entrepôt actif
          </label>
        )}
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
            {envoi ? 'Enregistrement…' : entrepot ? 'Enregistrer' : 'Créer l’entrepôt'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
