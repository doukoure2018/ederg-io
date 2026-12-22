import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, formatDate, messageErreur, periode, type ImportRapport, type Recrutement } from '../api'
import BilanImport from '../components/BilanImport'
import Modale from '../components/Modale'
import TableRecrutements from '../components/TableRecrutements'
import TraiterEcart from '../components/TraiterEcart'

export default function Rapport() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [rapport, setRapport] = useState<ImportRapport | null>(null)
  const [recrutements, setRecrutements] = useState<Recrutement[] | null>(null)
  const [ecartsSeuls, setEcartsSeuls] = useState(false)
  const [erreur, setErreur] = useState('')
  const [aTraiter, setATraiter] = useState<Recrutement | null>(null)
  const [annulation, setAnnulation] = useState(false)
  const [envoi, setEnvoi] = useState(false)

  const charger = useCallback(async () => {
    try {
      const [r, liste] = await Promise.all([
        api<ImportRapport>(`/api/rapports/${id}`),
        api<Recrutement[]>(`/api/rapports/${id}/recrutements`),
      ])
      setRapport(r)
      setRecrutements(liste)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [id])

  useEffect(() => {
    charger()
  }, [charger])

  async function annuler() {
    setEnvoi(true)
    try {
      await api(`/api/rapports/${id}/annuler`, { method: 'POST' })
      navigate('/rapports')
    } catch (e) {
      setErreur(messageErreur(e))
      setAnnulation(false)
      setEnvoi(false)
    }
  }

  async function rouvrir(r: Recrutement) {
    try {
      await api(`/api/ecarts/${r.id}/rouvrir`, { method: 'POST' })
      charger()
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }

  const visibles = (recrutements ?? []).filter((r) => !ecartsSeuls || r.ecart)

  return (
    <>
      <p className="fil">
        <Link to="/rapports">← Tous les rapports</Link>
      </p>
      <div className="titre-page">
        <h1>Rapport du {rapport ? periode(rapport) : '…'}</h1>
        {rapport?.statut === 'ACTIF' && (
          <button className="bouton discret" onClick={() => setAnnulation(true)}>
            Annuler cet import
          </button>
        )}
      </div>

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}

      {rapport && (
        <>
          <p className="muet">
            {rapport.nom_fichier} · importé le {formatDate.format(new Date(rapport.importe_le))}
            {rapport.importe_par && ` par ${rapport.importe_par}`}
          </p>
          {rapport.statut !== 'ACTIF' && (
            <p className="alerte ambre">
              Cet import n’est plus en vigueur ({rapport.statut === 'ANNULE' ? 'annulé' : 'remplacé'}).
            </p>
          )}
          <BilanImport
            lignes={rapport.nb_lignes}
            mouvements={rapport.mouvements}
            recrutements={rapport.nb_recrutements}
            rapproches={rapport.nb_rapproches}
            ecarts={rapport.nb_ecarts}
          />
        </>
      )}

      {recrutements !== null && recrutements.length > 0 && (
        <>
          <div className="titre-page">
            <h2>Recrutements</h2>
            <label className="case">
              <input type="checkbox" checked={ecartsSeuls} onChange={(e) => setEcartsSeuls(e.target.checked)} />
              Écarts seulement
            </label>
          </div>
          {visibles.length === 0 ? (
            <p className="muet vide">Aucun écart dans ce rapport.</p>
          ) : (
            <TableRecrutements recrutements={visibles} onTraiter={setATraiter} onRouvrir={rouvrir} />
          )}
        </>
      )}
      {recrutements !== null && recrutements.length === 0 && rapport?.statut === 'ACTIF' && (
        <p className="muet vide">Ce rapport ne contient aucun recrutement.</p>
      )}

      {aTraiter && (
        <TraiterEcart
          ecart={aTraiter}
          onFermer={() => setATraiter(null)}
          onTraite={() => {
            setATraiter(null)
            charger()
          }}
        />
      )}
      {annulation && rapport && (
        <Modale titre="Annuler cet import" onFermer={() => setAnnulation(false)}>
          <p>
            Le rapport du <strong>{periode(rapport)}</strong> sera retiré. Les décodeurs qu’il avait fait passer en
            « vendu » reviendront dans le stock de leur point de vente. Vous pourrez le réimporter ensuite.
          </p>
          <div className="modale-actions">
            <button className="bouton discret" onClick={() => setAnnulation(false)}>
              Conserver l’import
            </button>
            <button className="bouton principal" disabled={envoi} onClick={annuler}>
              {envoi ? 'Annulation…' : 'Annuler l’import'}
            </button>
          </div>
        </Modale>
      )}
    </>
  )
}
