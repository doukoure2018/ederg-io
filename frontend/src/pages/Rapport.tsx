import { useGere } from '../auth'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, formatDate, jour, messageErreur, periode, type ActivitePdv, type ImportRapport, type Performances, type Recrutement } from '../api'
import ActiviteParPdv from '../components/ActiviteParPdv'
import BilanImport from '../components/BilanImport'
import Modale from '../components/Modale'
import TableRecrutements from '../components/TableRecrutements'
import TraiterEcart from '../components/TraiterEcart'

export default function Rapport() {
  const gere = useGere()
  const { id } = useParams()
  const navigate = useNavigate()
  const [rapport, setRapport] = useState<ImportRapport | null>(null)
  const [recrutements, setRecrutements] = useState<Recrutement[] | null>(null)
  const [activite, setActivite] = useState<ActivitePdv[] | null>(null)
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
      // Activité par point de vente : seulement pour l'import en vigueur, sur ses propres dates.
      if (r.statut === 'ACTIF') {
        const p = await api<Performances>(`/api/performances?du=${r.date_debut}&au=${r.date_fin}`)
        setActivite(
          p.points_de_vente.filter((l) => l.recrutements + l.recrutements_tnt + l.reabonnements + l.reabonnements_tnt + l.modifications + l.prestations + l.echanges > 0),
        )
      } else {
        setActivite(null)
      }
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
        {rapport?.statut === 'ACTIF' && gere && (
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
            recrutementsTnt={rapport.nb_recrutements_tnt}
            rapproches={rapport.nb_rapproches}
            surStockDepart={rapport.nb_sur_stock_depart}
            avantStockDepart={rapport.nb_avant_stock_depart}
            reabonnements={rapport.reabonnements}
            operations={rapport.operations}
            vad={rapport.vad}
            ecarts={rapport.nb_ecarts}
          />
        </>
      )}

      {activite !== null && activite.length > 0 && (
        <>
          <div className="titre-page">
            <h2>Activité par point de vente</h2>
            <span className="muet">{rapport ? `le ${jour(rapport.date_debut)}` : ''}</span>
          </div>
          <p className="muet petit-texte">
            Recrutement : mouvement CREAT du groupe KU (satellite), compté par abonné. Recrutement TNT : mouvement
            CREAT du tableau TNT, en bas du rapport. Réabonnement : mouvements REAAP et REAAV, comptés par opération
            (un abonné qui réabonne deux fois dans la journée compte deux fois). Modification : MODART.
            Prestation : PREST. Échange : PAYECH.
          </p>
          <ActiviteParPdv lignes={activite} />
        </>
      )}

      {recrutements !== null && recrutements.length > 0 && (
        <>
          <div className="titre-page">
            <h2>Détail des recrutements</h2>
            <label className="case">
              <input type="checkbox" checked={ecartsSeuls} onChange={(e) => setEcartsSeuls(e.target.checked)} />
              Écarts seulement
            </label>
          </div>
          {visibles.length === 0 ? (
            <p className="muet vide">Aucun écart dans ce rapport.</p>
          ) : (
            <TableRecrutements recrutements={visibles} onTraiter={gere ? setATraiter : undefined} onRouvrir={gere ? rouvrir : undefined} />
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
