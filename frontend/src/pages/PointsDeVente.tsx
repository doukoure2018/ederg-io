import { useGere } from '../auth'
import Pagine from '../components/Pagination'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, formatNombre, jour, messageErreur, type PdvImportBilan, type PointDeVente, type StockDepartBilan } from '../api'
import BoutonExport from '../components/BoutonExport'
import Modale from '../components/Modale'

type Dialogue = { type: 'nouveau' } | { type: 'edition'; pdv: PointDeVente } | { type: 'import' } | { type: 'stock' }

export default function PointsDeVente() {
  const gere = useGere()
  const [liste, setListe] = useState<PointDeVente[] | null>(null)
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  const [recherche, setRecherche] = useState('')
  const [localite, setLocalite] = useState('')
  const [inactifs, setInactifs] = useState(false)
  const [dialogue, setDialogue] = useState<Dialogue | null>(null)

  const charger = useCallback(async () => {
    try {
      setListe(await api<PointDeVente[]>('/api/points-de-vente'))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [])

  useEffect(() => {
    charger()
  }, [charger])

  const localites = useMemo(
    () => [...new Set((liste ?? []).map((p) => p.localite).filter((l): l is string => !!l))].sort(),
    [liste],
  )

  const visibles = useMemo(() => {
    const motif = recherche.trim().toLowerCase()
    return (liste ?? []).filter(
      (p) =>
        (inactifs || p.actif) &&
        (!localite || p.localite === localite) &&
        (!motif || p.nom.toLowerCase().includes(motif) || (p.numero ?? '').includes(motif)),
    )
  }, [liste, recherche, localite, inactifs])

  const nbInactifs = (liste ?? []).filter((p) => !p.actif).length
  const sansNumero = (liste ?? []).filter((p) => p.actif && !p.numero).length

  return (
    <>
      <div className="titre-page">
        <h1>Points de vente</h1>
        <div className="rangee">
          <BoutonExport chemin="/api/exports/stock-pdv" />
          {gere && (
            <button className="bouton discret" onClick={() => setDialogue({ type: 'stock' })}>
              Importer le stock de départ
            </button>
          )}
          <button className="bouton discret" onClick={() => setDialogue({ type: 'import' })}>
            Importer une liste
          </button>
          <button className="bouton principal" onClick={() => setDialogue({ type: 'nouveau' })}>
            Nouveau point de vente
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
      {sansNumero > 0 && (
        <p className="alerte ambre">
          {sansNumero} point{sansNumero > 1 ? 's' : ''} de vente sans numéro Canal+ : {sansNumero > 1 ? 'ils ne pourront' : 'il ne pourra'}{' '}
          pas être rapproché{sansNumero > 1 ? 's' : ''} du rapport journalier.
        </p>
      )}

      {liste !== null && liste.length === 0 ? (
        <div className="carte">
          <h2>Aucun point de vente pour l’instant</h2>
          <p>Importez votre liste Excel (colonnes NO, DA, LOCALITE) ou ajoutez les points de vente un par un.</p>
          <button className="bouton principal" onClick={() => setDialogue({ type: 'import' })}>
            Importer une liste
          </button>
        </div>
      ) : (
        <div className="filtres">
          <input
            type="search"
            placeholder="Rechercher un nom ou un numéro"
            aria-label="Rechercher"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />
          <select aria-label="Localité" value={localite} onChange={(e) => setLocalite(e.target.value)}>
            <option value="">Toutes les localités</option>
            {localites.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
          <label className="case">
            <input type="checkbox" checked={inactifs} onChange={(e) => setInactifs(e.target.checked)} />
            Afficher les désactivés ({nbInactifs})
          </label>
        </div>
      )}

      {liste === null && !erreur && <p className="muet">Chargement…</p>}
      {liste !== null && liste.length > 0 && visibles.length === 0 && (
        <p className="muet vide">Aucun point de vente ne correspond à ces critères.</p>
      )}

      {visibles.length > 0 && (
        <>
          <p className="muet">
            {formatNombre.format(visibles.length)} point{visibles.length > 1 ? 's' : ''} de vente
          </p>
          <Pagine lignes={visibles}>
{(lignesPage) => (
<div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Numéro</th>
                  <th>Nom</th>
                  <th>Localité</th>
                  <th className="nombre">Stock</th>
                  <th className="nombre">Vendus</th>
                  <th>
                    <span className="sr">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {lignesPage.map((p) => (
                  <tr key={p.id} className={p.actif ? '' : 'inactif'}>
                    <td data-libelle="Numéro">{p.numero ? <code>{p.numero}</code> : <span className="pastille ambre">Sans numéro</span>}</td>
                    <td data-libelle="Nom">
                      <Link to={`/points-de-vente/${p.id}`}>{p.nom}</Link>
                      {!p.actif && <span className="pastille gris"> Désactivé</span>}
                    </td>
                    <td data-libelle="Localité">{p.localite ?? '—'}</td>
                    <td data-libelle="Stock" className="nombre">
                      {formatNombre.format(p.stock)}
                      {(p.stock_tnt > 0 || p.stock_nu > 0) && (
                        <div className="petit-texte muet">
                          {[
                            `Sat. ${formatNombre.format(p.stock - p.stock_tnt - p.stock_nu)}`,
                            p.stock_tnt > 0 && `TNT ${formatNombre.format(p.stock_tnt)}`,
                            p.stock_nu > 0 && `Nus ${formatNombre.format(p.stock_nu)}`,
                          ]
                            .filter(Boolean)
                            .join(', ')}
                        </div>
                      )}
                    </td>
                    <td data-libelle="Vendus" className="nombre">
                      {formatNombre.format(p.vendus)}
                    </td>
                    <td className="actions">
                      <button className="bouton discret petit" onClick={() => setDialogue({ type: 'edition', pdv: p })}>
                        Modifier
                      </button>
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

      {(dialogue?.type === 'nouveau' || dialogue?.type === 'edition') && (
        <FormulairePdv
          pdv={dialogue.type === 'edition' ? dialogue.pdv : undefined}
          onFermer={() => setDialogue(null)}
          onEnregistre={() => {
            setDialogue(null)
            setMessage('')
            charger()
          }}
        />
      )}
      {dialogue?.type === 'stock' && (
        <ImportStock
          onFermer={() => setDialogue(null)}
          onImporte={(bilan) => {
            setDialogue(null)
            setMessage(
              `Stock de départ enregistré au ${jour(bilan.date_situation)} : ${bilan.retenus} points de vente, ${formatNombre.format(bilan.total)} décodeurs, ${bilan.anomalies.length} ligne(s) écartée(s).`,
            )
            charger()
          }}
        />
      )}
      {dialogue?.type === 'import' && (
        <ImportPdv
          onFermer={() => setDialogue(null)}
          onImporte={(bilan) => {
            setDialogue(null)
            setMessage(
              `Import terminé : ${bilan.nouveaux.length} ajouté(s), ${bilan.modifies.length} mis à jour, ${bilan.anomalies.length} ligne(s) écartée(s).`,
            )
            charger()
          }}
        />
      )}
    </>
  )
}

function FormulairePdv(props: { pdv?: PointDeVente; onFermer: () => void; onEnregistre: () => void }) {
  const { pdv } = props
  const [numero, setNumero] = useState(pdv?.numero ?? '')
  const [nom, setNom] = useState(pdv?.nom ?? '')
  const [localite, setLocalite] = useState(pdv?.localite ?? '')
  const [actif, setActif] = useState(pdv?.actif ?? true)
  const [vad, setVad] = useState(pdv?.vad ?? false)
  const [depart, setDepart] = useState(String(pdv?.stock_depart ?? 0))
  const gere = useGere()
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    const corps = { numero: numero.trim() || null, nom, localite: localite || null }
    try {
      if (pdv) await api(`/api/points-de-vente/${pdv.id}`, { method: 'PATCH', body: { ...corps, actif, vad, ...(gere ? { stock_depart: Number(depart) } : {}) } })
      else await api('/api/points-de-vente', { method: 'POST', body: corps })
      props.onEnregistre()
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={pdv ? 'Modifier le point de vente' : 'Nouveau point de vente'} onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <label className="champ">
          Numéro Canal+
          <input
            value={numero}
            onChange={(e) => setNumero(e.target.value)}
            inputMode="numeric"
            placeholder="ex. 44974"
            autoFocus
          />
          <span className="aide">
            C’est le numéro du point de vente dans le rapport journalier. Laissez vide s’il n’est pas encore connu.
          </span>
        </label>
        <label className="champ">
          Nom
          <input value={nom} onChange={(e) => setNom(e.target.value)} minLength={2} maxLength={120} required />
        </label>
        <label className="champ">
          Localité (facultatif)
          <input value={localite} onChange={(e) => setLocalite(e.target.value)} maxLength={80} />
        </label>
        {pdv && gere && (
          <label className="champ">
            Stock de départ (décodeurs sans numéro)
            <input type="number" inputMode="numeric" min={0} max={100000} value={depart} onChange={(e) => setDepart(e.target.value)} required />
            <span className="aide">
              {pdv.stock_depart_le
                ? `Situation du ${jour(pdv.stock_depart_le)}. Il en reste ${pdv.sans_numero} après les ventes du rapport.`
                : 'Ce que le point de vente détenait avant la mise en service. Laissez 0 s’il n’avait rien.'}
            </span>
          </label>
        )}
        {pdv && (
          <label className="case">
            <input type="checkbox" checked={vad} onChange={(e) => setVad(e.target.checked)} />
            Point de vente VAD (compté dans la colonne « Recrut. VAD » du suivi mensuel)
          </label>
        )}
        {pdv && (
          <label className="case">
            <input type="checkbox" checked={actif} onChange={(e) => setActif(e.target.checked)} />
            Point de vente actif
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
            {envoi ? 'Enregistrement…' : pdv ? 'Enregistrer' : 'Ajouter'}
          </button>
        </div>
      </form>
    </Modale>
  )
}

function ImportPdv(props: { onFermer: () => void; onImporte: (bilan: PdvImportBilan) => void }) {
  const [fichier, setFichier] = useState<File | null>(null)
  const [apercu, setApercu] = useState<PdvImportBilan | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function envoyer(simulation: boolean) {
    if (!fichier) return
    setErreur('')
    setEnvoi(true)
    const corps = new FormData()
    corps.append('fichier', fichier)
    corps.append('simulation', String(simulation))
    try {
      const bilan = await api<PdvImportBilan>('/api/points-de-vente/import', { method: 'POST', body: corps })
      if (simulation) setApercu(bilan)
      else props.onImporte(bilan)
    } catch (err) {
      setErreur(messageErreur(err))
    } finally {
      setEnvoi(false)
    }
  }

  const aEcrire = apercu ? apercu.nouveaux.length + apercu.modifies.length : 0

  return (
    <Modale titre="Importer une liste de points de vente" onFermer={props.onFermer} large>
      {apercu === null ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            envoyer(true)
          }}
        >
          <label className="champ">
            Fichier Excel (.xlsx) ou CSV
            <input
              type="file"
              accept=".xlsx,.csv"
              onChange={(e) => setFichier(e.target.files?.[0] ?? null)}
              required
            />
            <span className="aide">
              Le fichier doit contenir une ligne d’en-tête avec les colonnes NO, DA et LOCALITE. Les autres colonnes
              sont ignorées. Un point de vente déjà connu (même numéro) est mis à jour, jamais dupliqué.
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
            {formatNombre.format(apercu.lignes_lues)} lignes lues dans <strong>{fichier?.name}</strong>. Rien n’est
            encore écrit.
          </p>
          <dl className="chiffres">
            <div>
              <dt>À ajouter</dt>
              <dd>{apercu.nouveaux.length}</dd>
            </div>
            <div>
              <dt>À mettre à jour</dt>
              <dd>{apercu.modifies.length}</dd>
            </div>
            <div>
              <dt>Déjà à jour</dt>
              <dd>{apercu.inchanges}</dd>
            </div>
            <div>
              <dt>Écartées</dt>
              <dd>{apercu.anomalies.length}</dd>
            </div>
          </dl>

          {apercu.modifies.length > 0 && (
            <>
              <h3 className="petit-texte">Mises à jour</h3>
              <ul className="liste-bilan">
                {apercu.modifies.map((m) => (
                  <li key={m.numero}>
                    <code>{m.numero}</code> · {m.avant.nom} ({m.avant.localite ?? '—'}) → <strong>{m.apres.nom}</strong> (
                    {m.apres.localite ?? '—'})
                  </li>
                ))}
              </ul>
            </>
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
              Choisir un autre fichier
            </button>
            <button className="bouton principal" disabled={envoi || aEcrire === 0} onClick={() => envoyer(false)}>
              {envoi ? 'Import…' : aEcrire === 0 ? 'Rien à importer' : `Importer ${aEcrire} point(s) de vente`}
            </button>
          </div>
        </>
      )}
    </Modale>
  )
}

function ImportStock(props: { onFermer: () => void; onImporte: (bilan: StockDepartBilan) => void }) {
  const [fichier, setFichier] = useState<File | null>(null)
  const [situation, setSituation] = useState(new Date().toISOString().slice(0, 10))
  const [apercu, setApercu] = useState<StockDepartBilan | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function envoyer(simulation: boolean) {
    if (!fichier) return
    setErreur('')
    setEnvoi(true)
    const corps = new FormData()
    corps.append('fichier', fichier)
    corps.append('date_situation', situation)
    corps.append('simulation', String(simulation))
    try {
      const bilan = await api<StockDepartBilan>('/api/points-de-vente/stock-depart', { method: 'POST', body: corps })
      if (simulation) setApercu(bilan)
      else props.onImporte(bilan)
    } catch (err) {
      setErreur(messageErreur(err))
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Importer le stock de départ des points de vente" onFermer={props.onFermer} large>
      {apercu === null ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            envoyer(true)
          }}
        >
          <label className="champ">
            Situation au
            <input type="date" value={situation} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setSituation(e.target.value)} required />
            <span className="aide">
              Le jour où ces quantités ont été relevées. Les ventes du rapport Canal+ à partir de ce jour seront
              retirées de ce stock.
            </span>
          </label>
          <label className="champ">
            Fichier Excel (.xlsx) ou CSV
            <input type="file" accept=".xlsx,.csv" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} required />
            <span className="aide">
              Une ligne d’en-tête avec NO (numéro du point de vente), DA (nom) et G (nombre de décodeurs détenus). Les
              autres colonnes sont ignorées. Seuls les points de vente du fichier sont modifiés.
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
            {formatNombre.format(apercu.lignes_lues)} lignes lues dans <strong>{fichier?.name}</strong>, quantité prise
            dans la colonne « {apercu.colonne} », situation au {jour(apercu.date_situation)}. Rien n’est encore écrit.
          </p>
          <dl className="chiffres">
            <div>
              <dt>Points de vente retenus</dt>
              <dd>{apercu.retenus}</dd>
            </div>
            <div>
              <dt>Décodeurs au total</dt>
              <dd>{formatNombre.format(apercu.total)}</dd>
            </div>
            <div>
              <dt>Stocks qui changent</dt>
              <dd>{apercu.modifies.length}</dd>
            </div>
            <div>
              <dt>Lignes écartées</dt>
              <dd>{apercu.anomalies.length}</dd>
            </div>
          </dl>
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
              {envoi ? 'Import…' : apercu.retenus === 0 ? 'Rien à importer' : `Enregistrer le stock de ${apercu.retenus} points de vente`}
            </button>
          </div>
        </>
      )}
    </Modale>
  )
}
