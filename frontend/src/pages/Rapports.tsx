import Pagine from '../components/Pagination'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  api,
  formatDate,
  formatNombre,
  jour,
  EXPLICATION_ECART,
  LIBELLE_ECART,
  messageErreur,
  periode,
  type ImportBilan,
  type ImportRapport,
} from '../api'
import BilanImport from '../components/BilanImport'
import Modale from '../components/Modale'

const LIBELLE_STATUT = { ACTIF: 'En vigueur', REMPLACE: 'Remplacé', ANNULE: 'Annulé' }

export default function Rapports() {
  const navigate = useNavigate()
  const [liste, setListe] = useState<ImportRapport[] | null>(null)
  const [tous, setTous] = useState(false)
  const [erreur, setErreur] = useState('')
  const [importOuvert, setImportOuvert] = useState(false)

  const charger = useCallback(async () => {
    try {
      setListe(await api<ImportRapport[]>(`/api/rapports${tous ? '?tous=true' : ''}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [tous])

  useEffect(() => {
    charger()
  }, [charger])

  return (
    <>
      <div className="titre-page">
        <h1>Rapports Canal+</h1>
        <button className="bouton principal" onClick={() => setImportOuvert(true)}>
          Importer un rapport
        </button>
      </div>

      <p className="muet">
        Le rapport d’un jour, d’une semaine ou d’un mois : chaque opération est rangée à son jour. Un même jour n’est
        importé qu’une fois.
      </p>
      <div className="filtres">
        <label className="case">
          <input type="checkbox" checked={tous} onChange={(e) => setTous(e.target.checked)} />
          Afficher aussi les imports remplacés ou annulés
        </label>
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
          <h2>Aucun rapport importé</h2>
          <p>
            Importez le rapport d’activité détaillé reçu de Canal+ (un jour, une semaine ou un mois), tel quel, sans l’ouvrir dans Excel. Un aperçu vous
            est montré avant tout enregistrement.
          </p>
          <button className="bouton principal" onClick={() => setImportOuvert(true)}>
            Importer un rapport
          </button>
        </div>
      )}

      {liste !== null && liste.length > 0 && (
        <Pagine lignes={liste}>
{(lignesPage) => (
<div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Rapport du</th>
                <th className="nombre">Lignes</th>
                <th className="nombre">Recrutements</th>
                <th className="nombre">Rapprochés</th>
                <th className="nombre">Écarts</th>
                <th>Importé</th>
                {tous && <th>Statut</th>}
              </tr>
            </thead>
            <tbody>
              {lignesPage.map((r) => (
                <tr key={r.id} className={r.statut === 'ACTIF' ? '' : 'inactif'}>
                  <td data-libelle="Nom">
                    {r.statut === 'ACTIF' ? <Link to={`/rapports/${r.id}`}>{periode(r)}</Link> : periode(r)}
                    {r.historique && (
                      <span className="pastille gris" title="Rapport d’avant le suivi du stock : compté dans les chiffres, sans effet sur le stock">
                        Historique
                      </span>
                    )}
                  </td>
                  <td data-libelle="Lignes" className="nombre">
                    {formatNombre.format(r.nb_lignes)}
                  </td>
                  <td data-libelle="Recrutements" className="nombre">
                    {formatNombre.format(r.nb_recrutements)}
                  </td>
                  <td data-libelle="Rapprochés" className="nombre">
                    {formatNombre.format(r.nb_rapproches)}
                  </td>
                  <td data-libelle="Écarts" className="nombre">
                    {r.nb_ecarts > 0 && r.statut === 'ACTIF' ? (
                      <span className="pastille rouge">{formatNombre.format(r.nb_ecarts)}</span>
                    ) : (
                      formatNombre.format(r.nb_ecarts)
                    )}
                  </td>
                  <td data-libelle="Importé">
                    {formatDate.format(new Date(r.importe_le))}
                    {r.importe_par && <span className="muet"> par {r.importe_par}</span>}
                  </td>
                  {tous && (
                    <td data-libelle="Statut">
                      <span className={r.statut === 'ACTIF' ? 'pastille vert' : 'pastille gris'}>
                        {LIBELLE_STATUT[r.statut]}
                      </span>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
)}
</Pagine>
      )}

      {importOuvert && (
        <ImportRapportModale
          onFermer={() => setImportOuvert(false)}
          onImporte={(id) => navigate(`/rapports/${id}`)}
        />
      )}
    </>
  )
}

function ImportRapportModale(props: { onFermer: () => void; onImporte: (id: number) => void }) {
  const [fichier, setFichier] = useState<File | null>(null)
  const [apercu, setApercu] = useState<ImportBilan | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const [historique, setHistorique] = useState(false)

  async function envoyer(simulation: boolean, enHistorique = historique) {
    if (!fichier) return
    setErreur('')
    setEnvoi(true)
    const corps = new FormData()
    corps.append('fichier', fichier)
    corps.append('simulation', String(simulation))
    // Le remplacement n'est demandé qu'après que l'aperçu l'a annoncé à l'utilisateur.
    corps.append('remplacer', String(!simulation && !!apercu?.remplace))
    corps.append('historique', String(enHistorique))
    try {
      const bilan = await api<ImportBilan>('/api/rapports/import', { method: 'POST', body: corps })
      if (simulation) setApercu(bilan)
      else if (bilan.import_id) props.onImporte(bilan.import_id)
    } catch (err) {
      setErreur(messageErreur(err))
    } finally {
      setEnvoi(false)
    }
  }

  // Création, depuis l'aperçu, des points de vente que le rapport cite et que la liste n'a pas.
  const [creation, setCreation] = useState('')
  const [crees, setCrees] = useState('')

  async function creer(pdvs: ImportBilan['pdvs_inconnus']) {
    setCreation(pdvs.length > 1 ? 'tous' : pdvs[0].numero)
    setErreur('')
    setCrees('')
    const refus: string[] = []
    let faits = 0
    for (const p of pdvs) {
      try {
        await api('/api/points-de-vente', { method: 'POST', body: { numero: p.numero, nom: p.nom || `Point de vente ${p.numero}` } })
        faits += 1
      } catch (e) {
        refus.push(`${p.numero} : ${messageErreur(e)}`)
      }
    }
    setCreation('')
    if (faits > 0) setCrees(`${faits} point(s) de vente créé(s). L’aperçu a été recalculé.`)
    // L'aperçu est refait : les lignes de ces points de vente se rapprochent maintenant.
    if (faits > 0) await envoyer(true)
    if (refus.length > 0) setErreur(refus.join(' ; '))
  }

  const nbEcarts = apercu ? Object.values(apercu.ecarts).reduce((a, b) => a + b, 0) : 0

  return (
    <Modale titre="Importer un rapport Canal+" onFermer={props.onFermer} large>
      {apercu === null ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            envoyer(true)
          }}
        >
          <label className="champ">
            Rapport d’activité détaillé (.csv ou .xlsx)
            <input type="file" accept=".csv,.xlsx" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} required />
            <span className="aide">
              Rapport d’un jour, d’une semaine ou d’un mois (20 Mo au plus). Déposez le fichier tel que reçu de Canal+. S’il a été ouvert puis enregistré dans Excel, les numéros de
              carte sont abîmés et l’import sera refusé.
            </span>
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
            <button className="bouton principal" disabled={envoi || !fichier}>
              {envoi ? 'Lecture…' : 'Voir l’aperçu'}
            </button>
          </div>
        </form>
      ) : (
        <>
          <p>
            Rapport du <strong>{periode(apercu)}</strong>
            {apercu.distributeur && <> · distributeur {apercu.distributeur}</>}. Rien n’est encore écrit.
          </p>
          {apercu.jours_ecartes.length > 0 && (
            <p className="alerte ambre" role="status">
              <strong>
                {apercu.jours_ecartes.length} jour{apercu.jours_ecartes.length > 1 ? 's' : ''} de ce fichier{' '}
                {apercu.jours_ecartes.length > 1 ? 'sont déjà importés' : 'est déjà importé'} ({apercu.jours_ecartes.map(jour).join(', ')}).
              </strong>{' '}
              {apercu.jours_ecartes.length > 1 ? 'Ils sont laissés' : 'Il est laissé'} de côté : {formatNombre.format(apercu.lignes_ecartees)} ligne(s)
              ignorée(s), rien n’est compté deux fois. Seule la période du {periode(apercu)} est importée.
            </p>
          )}
          {apercu.remplace && (
            <p className="alerte ambre">
              Ce rapport a déjà été importé le {formatDate.format(new Date(apercu.remplace.importe_le))}
              {apercu.remplace.importe_par ? ` par ${apercu.remplace.importe_par}` : ''}
              {apercu.remplace.identique ? ' (fichier identique)' : ' (fichier différent)'}. Un rapport n’est pas
              importé deux fois : si vous continuez, celui-ci <strong>remplace</strong> l’ancien, rien n’est compté en
              double.
            </p>
          )}
          {apercu.anterieur_au_suivi && (
            <label className="case option-historique">
              <input
                type="checkbox"
                checked={historique}
                disabled={envoi}
                onChange={(e) => {
                  setHistorique(e.target.checked)
                  envoyer(true, e.target.checked)
                }}
              />
              <span>
                <strong>Importer comme historique</strong>
                <span className="muet">
                  Ce rapport date d’avant le suivi du stock. En historique, ses chiffres comptent pour les
                  performances et le calcul des objectifs, sans toucher au stock et sans créer d’écarts.
                </span>
              </span>
            </label>
          )}
          <BilanImport
            lignes={apercu.lignes}
            mouvements={apercu.mouvements}
            recrutements={apercu.recrutements}
            recrutementsTnt={apercu.recrutements_tnt}
            rapproches={apercu.rapproches}
            surStockDepart={apercu.sur_stock_depart}
            avantStockDepart={apercu.avant_stock_depart}
            reabonnements={apercu.reabonnements}
            operations={apercu.operations}
            vad={apercu.vad}
            ecarts={nbEcarts}
          />

          {nbEcarts > 0 && (
            <>
              <h3>Écarts ({formatNombre.format(nbEcarts)})</h3>
              <p className="muet petit-texte">
                Un écart est une vente déclarée par Canal+ que le système n’arrive pas à faire correspondre à son
                stock. Rien n’est faux dans le rapport : c’est un point à vérifier. Un écart ne bloque pas l’import ;
                une fois la cause corrigée, réimportez le rapport et il disparaît.
              </p>
              <ul className="liste-ecarts">
                {Object.entries(apercu.ecarts).map(([code, nombre]) => (
                  <li key={code}>
                    <strong>
                      {formatNombre.format(nombre)} × {LIBELLE_ECART[code] ?? code}
                    </strong>
                    {EXPLICATION_ECART[code] && <span className="muet">{EXPLICATION_ECART[code]}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}

          {apercu.pdvs_inconnus.length > 0 && (
            <>
              <div className="section-titre">
                <h3>Points de vente absents de votre liste ({apercu.pdvs_inconnus.length})</h3>
                <button className="bouton discret petit" disabled={!!creation} onClick={() => creer(apercu.pdvs_inconnus)}>
                  {creation === 'tous' ? 'Création…' : `Créer les ${apercu.pdvs_inconnus.length}`}
                </button>
              </div>
              <p className="muet petit-texte">
                Le rapport cite ces points de vente, mais ils n’existent pas chez vous : leurs ventes ne peuvent pas
                être suivies. Créez-les ici avec le numéro et le nom du rapport ; l’aperçu est recalculé aussitôt. La
                localité se complète ensuite dans « Points de vente ».
              </p>
              <ul className="liste-bilan">
                {apercu.pdvs_inconnus.map((p) => (
                  <li key={p.numero} className="ligne-action">
                    <span>
                      <code>{p.numero}</code> {p.nom}
                      <span className="muet">
                        {' '}
                        · {p.lignes} ligne{p.lignes > 1 ? 's' : ''}
                        {p.recrutements > 0 && `, ${p.recrutements} recrutement${p.recrutements > 1 ? 's' : ''}`}
                      </span>
                    </span>
                    <button className="bouton discret petit" disabled={!!creation} onClick={() => creer([p])}>
                      {creation === p.numero ? 'Création…' : 'Créer'}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {crees && (
            <p className="succes" role="status">
              {crees}
            </p>
          )}

          {erreur && (
            <p className="alerte" role="alert">
              {erreur}
            </p>
          )}
          <div className="modale-actions">
            <button
              className="bouton discret"
              onClick={() => {
                setApercu(null)
                setHistorique(false)
              }}
            >
              Choisir un autre fichier
            </button>
            <button className="bouton principal" disabled={envoi} onClick={() => envoyer(false)}>
              {envoi ? 'Import…' : apercu.remplace ? 'Remplacer l’import existant' : 'Importer ce rapport'}
            </button>
          </div>
        </>
      )}
    </Modale>
  )
}
