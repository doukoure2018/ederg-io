import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, formatNombre, jour, messageErreur, type ImportRapport, type Performances as Donnees } from '../api'
import ActiviteParPdv from '../components/ActiviteParPdv'
import BoutonExport from '../components/BoutonExport'

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

const date = (j: string) => {
  const [a, m, d] = j.split('-').map(Number)
  return new Date(a, m - 1, d)
}

function decaler(j: string, jours: number) {
  const d = date(j)
  d.setDate(d.getDate() + jours)
  return iso(d)
}

const AUJOURD_HUI = () => iso(new Date())
const duree = (du: string, au: string) => Math.round((date(au).getTime() - date(du).getTime()) / 86_400_000) + 1

/** Les raccourcis de période. `dernier` est le jour du dernier rapport importé. */
function raccourcis(dernier: string | null) {
  const auj = AUJOURD_HUI()
  const d = new Date()
  return [
    ...(dernier ? [{ libelle: 'Dernier rapport', du: dernier, au: dernier }] : []),
    { libelle: '7 jours', du: decaler(auj, -6), au: auj },
    { libelle: '30 jours', du: decaler(auj, -29), au: auj },
    { libelle: 'Ce mois', du: iso(new Date(d.getFullYear(), d.getMonth(), 1)), au: auj },
    {
      libelle: 'Mois dernier',
      du: iso(new Date(d.getFullYear(), d.getMonth() - 1, 1)),
      au: iso(new Date(d.getFullYear(), d.getMonth(), 0)),
    },
  ]
}

const JOUR_COURT = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })

/** Recrutements de chaque point de vente sur une période, d'après les rapports Canal+ importés. */
export default function Performances() {
  const [du, setDu] = useState(decaler(AUJOURD_HUI(), -29))
  const [au, setAu] = useState(AUJOURD_HUI())
  // Tous les jours pour lesquels un rapport est importé, du plus récent au plus ancien.
  const [joursImportes, setJoursImportes] = useState<string[]>([])
  const [recherche, setRecherche] = useState('')
  const [actifsSeulement, setActifsSeulement] = useState(false)
  const [parJour, setParJour] = useState(false)
  const [donnees, setDonnees] = useState<Donnees | null>(null)
  const [erreur, setErreur] = useState('')

  const charger = useCallback(async () => {
    try {
      setDonnees(await api<Donnees>(`/api/performances?du=${du}&au=${au}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [du, au])

  useEffect(() => {
    charger()
  }, [charger])

  useEffect(() => {
    api<ImportRapport[]>('/api/rapports')
      .then((rapports) => setJoursImportes([...new Set(rapports.map((r) => r.date_debut))].sort().reverse()))
      .catch(() => setJoursImportes([]))
  }, [])

  const choisir = (debut: string, fin: string) => {
    setDu(debut)
    setAu(fin)
  }
  const pas = duree(du, au)
  const unSeulJour = du === au

  const lignes = useMemo(() => {
    const motif = recherche.trim().toLowerCase()
    // Le rang est celui du classement complet : il ne change pas quand on filtre.
    return (donnees?.points_de_vente ?? [])
      .map((p, i) => ({ ...p, rang: i + 1 }))
      .filter((p) => !actifsSeulement || p.recrutements + p.recrutements_tnt + p.reabonnements + p.reabonnements_tnt + p.modifications + p.prestations + p.echanges > 0)
      .filter((p) => !motif || (p.nom ?? '').toLowerCase().includes(motif) || p.numdist.includes(motif))
  }, [donnees, recherche, actifsSeulement])

  const jours = useMemo(() => {
    const motif = recherche.trim().toLowerCase()
    return (donnees?.par_jour ?? []).filter((p) => !motif || (p.nom ?? '').toLowerCase().includes(motif) || p.numdist.includes(motif))
  }, [donnees, recherche])

  const ayantRecrute = (donnees?.points_de_vente ?? []).filter((p) => p.recrutements + p.recrutements_tnt > 0).length
  const total = donnees?.points_de_vente.length ?? 0

  return (
    <>
      <div className="titre-page">
        <h1>Performances</h1>
        <BoutonExport chemin={`/api/exports/activite?debut=${du}&fin=${au}`} />
      </div>
      <p className="muet">
        Recrutements et réabonnements de chaque point de vente, d’après les rapports Canal+ importés. Un recrutement
        est un mouvement CREAT du groupe KU (satellite), donc un décodeur vendu ; les CREAT du tableau TNT sont
        comptés à part. Les réabonnements (REAAP et REAAV), les modifications (MODART), les prestations (PREST) et les échanges
        (PAYECH) sont comptés par opération. « Par jour » donne le détail à
        chaque date.
      </p>

      <div className="filtres filtre-periode">
        <div className="segments" role="group" aria-label="Période">
          {raccourcis(joursImportes[0] ?? null).map((r) => (
            <button key={r.libelle} className={du === r.du && au === r.au ? 'actif' : undefined} onClick={() => choisir(r.du, r.au)}>
              {r.libelle}
            </button>
          ))}
        </div>
        <div className="periode">
          <button
            type="button"
            className="bouton discret petit"
            aria-label={unSeulJour ? 'Jour précédent' : 'Période précédente'}
            title={unSeulJour ? 'Jour précédent' : 'Période précédente'}
            onClick={() => choisir(decaler(du, -pas), decaler(au, -pas))}
          >
            ‹
          </button>
          <label htmlFor="perf-du">Du</label>
          <input
            id="perf-du"
            type="date"
            value={du}
            max={AUJOURD_HUI()}
            onChange={(e) => e.target.value && choisir(e.target.value, e.target.value > au ? e.target.value : au)}
          />
          <label htmlFor="perf-au">au</label>
          <input
            id="perf-au"
            type="date"
            value={au}
            max={AUJOURD_HUI()}
            onChange={(e) => e.target.value && choisir(e.target.value < du ? e.target.value : du, e.target.value)}
          />
          <button
            type="button"
            className="bouton discret petit"
            aria-label={unSeulJour ? 'Jour suivant' : 'Période suivante'}
            title={unSeulJour ? 'Jour suivant' : 'Période suivante'}
            disabled={au >= AUJOURD_HUI()}
            onClick={() => choisir(decaler(du, pas), decaler(au, pas))}
          >
            ›
          </button>
        </div>
      </div>
      {joursImportes.length > 0 && (
        <div className="jours-rapport">
          <span className="muet petit-texte">Voir un seul jour :</span>
          {joursImportes.slice(0, 14).map((j) => (
            <button
              key={j}
              type="button"
              className={du === j && au === j ? 'actif' : du <= j && j <= au ? 'dans-periode' : undefined}
              aria-pressed={du === j && au === j}
              onClick={() => choisir(j, j)}
            >
              {JOUR_COURT.format(date(j))}
            </button>
          ))}
        </div>
      )}
      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}
      {donnees === null && !erreur && <p className="muet">Chargement…</p>}

      {donnees !== null && (
        <>
          {donnees.jours_couverts.length === 0 ? (
            <p className="alerte ambre">
              Aucun rapport Canal+ n’est importé sur cette période : il n’y a rien à mesurer. Importez les rapports
              dans « Rapports Canal+ ».
            </p>
          ) : (
            <p className="muet petit-texte">
              {unSeulJour ? `Journée du ${jour(du)}` : `Du ${jour(du)} au ${jour(au)} (${pas} jours)`} — chiffres calculés sur{' '}
              {donnees.jours_couverts.length} rapport(s) importé(s) :{' '}
              {donnees.jours_couverts.length <= 6
                ? donnees.jours_couverts.map(jour).join(', ')
                : `du ${jour(donnees.jours_couverts[0])} au ${jour(donnees.jours_couverts[donnees.jours_couverts.length - 1])}`}
              . Les jours sans rapport importé ne sont pas comptés.
            </p>
          )}

          <dl className="chiffres">
            <div>
              <dt>Recrutements</dt>
              <dd>{formatNombre.format(donnees.recrutements)}</dd>
              <small className="muet">satellite (CREAT, groupe KU)</small>
            </div>
            <div>
              <dt>Recrutements TNT</dt>
              <dd>{formatNombre.format(donnees.recrutements_tnt)}</dd>
              <small className="muet">CREAT du tableau TNT</small>
            </div>
            <div>
              <dt>Réabonnements</dt>
              <dd>{formatNombre.format(donnees.reabonnements)}</dd>
              <small className="muet">satellite, + {formatNombre.format(donnees.reabonnements_tnt)} en TNT</small>
            </div>
            <div>
              <dt>Autres opérations</dt>
              <dd>{formatNombre.format(donnees.modifications + donnees.prestations + donnees.echanges)}</dd>
              <small className="muet">
                {formatNombre.format(donnees.modifications)} modifications, {formatNombre.format(donnees.prestations)}{' '}
                prestations, {formatNombre.format(donnees.echanges)} échanges
              </small>
            </div>
            <div>
              <dt>Points de vente ayant recruté</dt>
              <dd>
                {formatNombre.format(ayantRecrute)} <small className="muet">sur {formatNombre.format(total)}</small>
              </dd>
            </div>
          </dl>

          <div className="filtres">
            <input
              type="search"
              placeholder="Rechercher un point de vente"
              aria-label="Rechercher un point de vente"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
            />
            <div className="segments" role="group" aria-label="Présentation">
              <button className={!parJour ? 'actif' : undefined} onClick={() => setParJour(false)}>
                Cumul
              </button>
              <button className={parJour ? 'actif' : undefined} onClick={() => setParJour(true)}>
                Par jour
              </button>
            </div>
            {!parJour && (
              <label className="case">
                <input type="checkbox" checked={actifsSeulement} onChange={(e) => setActifsSeulement(e.target.checked)} />
                Masquer ceux sans activité
              </label>
            )}
          </div>

          {(parJour ? jours : lignes).length === 0 ? (
            <p className="muet vide">{parJour ? 'Aucune activité sur cette période.' : 'Aucun point de vente ne correspond.'}</p>
          ) : parJour ? (
            <ActiviteParPdv lignes={jours} parJour />
          ) : (
            <ActiviteParPdv lignes={lignes} avecStock />
          )}
        </>
      )}
    </>
  )
}
