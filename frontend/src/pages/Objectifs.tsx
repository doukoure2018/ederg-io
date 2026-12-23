import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  api,
  formatNombre,
  jour,
  messageErreur,
  periode,
  type Campagne,
  type CampagneDetail,
  type ObjectifsImportBilan,
} from '../api'
import BoutonExport from '../components/BoutonExport'
import Modale from '../components/Modale'

function pourcent(realise: number, objectif: number): number {
  return objectif > 0 ? Math.round((100 * realise) / objectif) : 0
}

export default function Objectifs() {
  const navigate = useNavigate()
  const { id } = useParams()
  const [campagnes, setCampagnes] = useState<Campagne[] | null>(null)
  const [detail, setDetail] = useState<CampagneDetail | null>(null)
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  const [dialogue, setDialogue] = useState<'import' | 'suppression' | null>(null)
  const [recherche, setRecherche] = useState('')
  const [tous, setTous] = useState(false)

  const charger = useCallback(async () => {
    try {
      const liste = await api<Campagne[]>('/api/objectifs')
      setCampagnes(liste)
      const choisie = liste.find((c) => String(c.id) === id) ?? liste[0]
      setDetail(choisie ? await api<CampagneDetail>(`/api/objectifs/${choisie.id}`) : null)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [id])

  useEffect(() => {
    charger()
  }, [charger])

  const lignes = useMemo(() => {
    if (!detail) return []
    const cle = recherche.trim().toLowerCase()
    return detail.lignes.filter(
      (l) =>
        (tous || cle !== '' || l.objectif > 0 || l.realise > 0) &&
        (cle === '' || l.nom.toLowerCase().includes(cle) || (l.numero ?? '').includes(cle)),
    )
  }, [detail, recherche, tous])

  const sansObjectif = detail ? detail.lignes.filter((l) => l.objectif === 0 && l.realise === 0).length : 0
  const atteints = detail ? detail.lignes.filter((l) => l.objectif > 0 && l.realise >= l.objectif).length : 0

  return (
    <>
      <div className="titre-page">
        <h1>Objectifs des points de vente</h1>
        <div className="rangee">
          {detail && <BoutonExport chemin={`/api/exports/objectifs/${detail.id}`} />}
          <button className="bouton principal" onClick={() => setDialogue('import')}>
            Importer des objectifs
          </button>
        </div>
      </div>

      {message && (
        <p className="succes" role="status">
          {message}
        </p>
      )}
      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}
      {campagnes === null && !erreur && <p className="muet">Chargement…</p>}

      {campagnes !== null && campagnes.length === 0 && (
        <div className="carte">
          <h2>Aucun objectif importé</h2>
          <p>
            Importez le fichier Excel des objectifs (colonnes NO, DA et G). Vous donnez un nom et une période à la
            campagne ; le réalisé est ensuite compté à partir des rapports Canal+ importés.
          </p>
          <button className="bouton principal" onClick={() => setDialogue('import')}>
            Importer des objectifs
          </button>
        </div>
      )}

      {detail && campagnes && (
        <>
          <div className="filtres">
            {campagnes.length > 1 ? (
              <select
                aria-label="Campagne"
                value={detail.id}
                onChange={(e) => navigate(`/objectifs/${e.target.value}`)}
              >
                {campagnes.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nom} — {periode(c)}
                  </option>
                ))}
              </select>
            ) : (
              <strong>{detail.nom}</strong>
            )}
            <span className="muet">
              Du {jour(detail.date_debut)} au {jour(detail.date_fin)}
            </span>
          </div>

          <dl className="chiffres">
            <div>
              <dt>Objectif</dt>
              <dd>{formatNombre.format(detail.objectif)}</dd>
            </div>
            <div>
              <dt>Réalisé</dt>
              <dd>{formatNombre.format(detail.realise)}</dd>
            </div>
            <div>
              <dt>Atteint</dt>
              <dd>{pourcent(detail.realise, detail.objectif)} %</dd>
            </div>
            <div>
              <dt>Points de vente à l’objectif</dt>
              <dd>
                {atteints} / {detail.nb_pdv}
              </dd>
            </div>
          </dl>
          <div className="jauge" aria-hidden="true">
            <span style={{ width: `${Math.min(pourcent(detail.realise, detail.objectif), 100)}%` }} />
          </div>

          <p className={detail.rapports_jusquau ? 'muet' : 'alerte ambre'}>
            {detail.rapports_jusquau
              ? `Réalisé compté sur les rapports Canal+ importés jusqu’au ${jour(detail.rapports_jusquau)} : tous les recrutements du point de vente, que le décodeur vienne de vos entrepôts ou non.`
              : 'Aucun rapport Canal+ importé sur cette période : le réalisé reste à zéro tant que les rapports ne sont pas importés.'}
          </p>

          <div className="filtres">
            <input
              type="search"
              placeholder="Rechercher un nom ou un numéro"
              aria-label="Rechercher un point de vente"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
            />
            <label className="case">
              <input type="checkbox" checked={tous} onChange={(e) => setTous(e.target.checked)} />
              Afficher aussi les points de vente sans objectif ({sansObjectif})
            </label>
          </div>

          {lignes.length === 0 ? (
            <p className="vide">Aucun point de vente ne correspond.</p>
          ) : (
            <div className="tableau-defilant">
              <table className="tableau">
                <thead>
                  <tr>
                    <th>Point de vente</th>
                    <th>Localité</th>
                    <th className="nombre">Objectif</th>
                    <th className="nombre">Réalisé</th>
                    <th className="nombre">Reste</th>
                    <th>Avancement</th>
                  </tr>
                </thead>
                <tbody>
                  {lignes.map((l) => {
                    const p = pourcent(l.realise, l.objectif)
                    return (
                      <tr key={l.pdv_id}>
                        <td data-libelle="Point de vente">
                          <Link to={`/points-de-vente/${l.pdv_id}`}>{l.nom}</Link>
                          <div className="muet petit-texte">N° {l.numero ?? '—'}</div>
                        </td>
                        <td data-libelle="Localité">{l.localite ?? '—'}</td>
                        <td className="nombre" data-libelle="Objectif">
                          {formatNombre.format(l.objectif)}
                        </td>
                        <td className="nombre" data-libelle="Réalisé">
                          {formatNombre.format(l.realise)}
                        </td>
                        <td className="nombre" data-libelle="Reste">
                          {formatNombre.format(Math.max(l.objectif - l.realise, 0))}
                        </td>
                        <td data-libelle="Avancement">
                          {l.objectif === 0 ? (
                            <span className="pastille gris">Sans objectif</span>
                          ) : (
                            <span className={p >= 100 ? 'pastille vert' : p >= 50 ? 'pastille ambre' : 'pastille gris'}>
                              {p >= 100 ? `Atteint · ${p} %` : `${p} %`}
                            </span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          <p className="muet petit-texte">
            Fichier {detail.nom_fichier ?? '—'}
            {detail.importe_par ? `, importé par ${detail.importe_par}` : ''}.{' '}
            <button className="lien" onClick={() => setDialogue('suppression')}>
              Supprimer cette campagne
            </button>
          </p>
        </>
      )}

      {dialogue === 'import' && (
        <ImportObjectifs
          campagne={detail}
          onFermer={() => setDialogue(null)}
          onImporte={(bilan, nom) => {
            setDialogue(null)
            setMessage(
              `Objectifs « ${nom} » enregistrés : ${bilan.retenus} points de vente, ${formatNombre.format(bilan.objectif_total)} recrutements visés, ${bilan.anomalies.length} ligne(s) écartée(s).`,
            )
            if (String(bilan.campagne_id) === id) charger()
            else navigate(`/objectifs/${bilan.campagne_id}`)
          }}
        />
      )}
      {dialogue === 'suppression' && detail && (
        <Suppression
          campagne={detail}
          onFermer={() => setDialogue(null)}
          onSupprime={() => {
            setDialogue(null)
            setMessage(`Campagne « ${detail.nom} » supprimée.`)
            if (id) navigate('/objectifs')
            else charger()
          }}
        />
      )}
    </>
  )
}

function Suppression(props: { campagne: Campagne; onFermer: () => void; onSupprime: () => void }) {
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function supprimer() {
    setEnvoi(true)
    try {
      await api(`/api/objectifs/${props.campagne.id}`, { method: 'DELETE' })
      props.onSupprime()
    } catch (e) {
      setErreur(messageErreur(e))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={`Supprimer la campagne « ${props.campagne.nom} » ?`} onFermer={props.onFermer}>
      <p>
        Les objectifs de cette campagne seront effacés. Les points de vente, le stock et les rapports ne sont pas
        touchés. Vous pourrez réimporter le fichier ensuite.
      </p>
      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}
      <div className="modale-actions">
        <button className="bouton discret" onClick={props.onFermer}>
          Garder la campagne
        </button>
        <button className="bouton principal" disabled={envoi} onClick={supprimer}>
          {envoi ? 'Suppression…' : 'Supprimer la campagne'}
        </button>
      </div>
    </Modale>
  )
}

function ImportObjectifs(props: {
  campagne: Campagne | null
  onFermer: () => void
  onImporte: (bilan: ObjectifsImportBilan, nom: string) => void
}) {
  const [fichier, setFichier] = useState<File | null>(null)
  const [nom, setNom] = useState('')
  const [debut, setDebut] = useState('')
  const [fin, setFin] = useState('')
  const [apercu, setApercu] = useState<ObjectifsImportBilan | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function envoyer(simulation: boolean) {
    if (!fichier) return
    setErreur('')
    setEnvoi(true)
    const corps = new FormData()
    corps.append('fichier', fichier)
    corps.append('nom', nom)
    corps.append('date_debut', debut)
    corps.append('date_fin', fin)
    corps.append('simulation', String(simulation))
    try {
      const bilan = await api<ObjectifsImportBilan>('/api/objectifs/import', { method: 'POST', body: corps })
      if (simulation) setApercu(bilan)
      else props.onImporte(bilan, nom.trim())
    } catch (err) {
      setErreur(messageErreur(err))
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Importer des objectifs" onFermer={props.onFermer} large>
      {apercu === null ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            envoyer(true)
          }}
        >
          <label className="champ">
            Nom de la campagne
            <input value={nom} onChange={(e) => setNom(e.target.value)} placeholder="ACTE 2" maxLength={80} required />
            {props.campagne && (
              <span className="aide">
                Reprenez le nom « {props.campagne.nom} » pour remplacer les objectifs de cette campagne ; un autre nom
                crée une nouvelle campagne.
              </span>
            )}
          </label>
          <div className="rangee">
            <label className="champ">
              Du
              <input type="date" value={debut} max={fin || undefined} onChange={(e) => setDebut(e.target.value)} required />
            </label>
            <label className="champ">
              Au
              <input type="date" value={fin} min={debut || undefined} onChange={(e) => setFin(e.target.value)} required />
            </label>
          </div>
          <label className="champ">
            Fichier Excel (.xlsx) ou CSV
            <input
              type="file"
              accept=".xlsx,.csv"
              onChange={(e) => setFichier(e.target.files?.[0] ?? null)}
              required
            />
            <span className="aide">
              Une ligne d’en-tête avec NO (numéro du point de vente), DA (nom) et G (objectif). Les colonnes PAR et SUP
              sont ignorées.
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
            {formatNombre.format(apercu.lignes_lues)} lignes lues dans <strong>{fichier?.name}</strong>, objectif pris
            dans la colonne « {apercu.colonne} ». Rien n’est encore écrit.
          </p>
          <dl className="chiffres">
            <div>
              <dt>Points de vente retenus</dt>
              <dd>{apercu.retenus}</dd>
            </div>
            <div>
              <dt>Objectif total</dt>
              <dd>{formatNombre.format(apercu.objectif_total)}</dd>
            </div>
            <div>
              <dt>Lignes écartées</dt>
              <dd>{apercu.anomalies.length}</dd>
            </div>
          </dl>
          <p>
            Campagne <strong>{nom.trim()}</strong>, du {jour(debut)} au {jour(fin)}.
          </p>
          {apercu.remplace && (
            <p className="alerte ambre">
              Une campagne de ce nom existe déjà : ses dates et ses objectifs seront remplacés par ceux de ce fichier
              ({apercu.modifies.length} objectif(s) modifié(s), {apercu.retires.length} point(s) de vente retiré(s)).
            </p>
          )}
          {apercu.modifies.length > 0 && (
            <ul className="liste-bilan">
              {apercu.modifies.map((m) => (
                <li key={m.numero}>
                  <code>{m.numero}</code> {m.nom} : {m.avant} → <strong>{m.apres}</strong>
                </li>
              ))}
            </ul>
          )}
          {apercu.anomalies.length > 0 && (
            <>
              <p className="alerte ambre">Ces lignes ne seront pas importées :</p>
              <ul className="liste-bilan">
                {apercu.anomalies.map((a) => (
                  <li key={a.ligne}>
                    Ligne {a.ligne} · {a.numero && <code>{a.numero}</code>} {a.nom}
                    <div className="muet">{a.motif}</div>
                  </li>
                ))}
              </ul>
            </>
          )}
          {erreur && (
            <p className="alerte" role="alert">
              {erreur}
            </p>
          )}
          <div className="modale-actions">
            <button className="bouton discret" onClick={() => setApercu(null)}>
              Modifier
            </button>
            <button className="bouton principal" disabled={envoi || apercu.retenus === 0} onClick={() => envoyer(false)}>
              {envoi ? 'Import…' : apercu.retenus === 0 ? 'Rien à importer' : `Enregistrer ${apercu.retenus} objectifs`}
            </button>
          </div>
        </>
      )}
    </Modale>
  )
}
