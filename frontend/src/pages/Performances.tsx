import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, formatNombre, jour, messageErreur, type Performances as Donnees } from '../api'
import ActiviteParPdv from '../components/ActiviteParPdv'
import BoutonExport from '../components/BoutonExport'

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

function ilYA(jours: number) {
  const d = new Date()
  d.setDate(d.getDate() - jours)
  return iso(d)
}

const PERIODES = [
  { libelle: '7 jours', jours: 6 },
  { libelle: '30 jours', jours: 29 },
  { libelle: '90 jours', jours: 89 },
]

/** Recrutements de chaque point de vente sur une période, d'après les rapports Canal+ importés. */
export default function Performances() {
  const [du, setDu] = useState(ilYA(29))
  const [au, setAu] = useState(iso(new Date()))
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

      <div className="filtres">
        <div className="segments" role="group" aria-label="Période">
          {PERIODES.map((p) => (
            <button
              key={p.jours}
              className={du === ilYA(p.jours) && au === iso(new Date()) ? 'actif' : undefined}
              onClick={() => {
                setDu(ilYA(p.jours))
                setAu(iso(new Date()))
              }}
            >
              {p.libelle}
            </button>
          ))}
        </div>
        <div className="periode">
          <label htmlFor="perf-du">Du</label>
          <input id="perf-du" type="date" value={du} max={au} onChange={(e) => e.target.value && setDu(e.target.value)} />
          <label htmlFor="perf-au">au</label>
          <input id="perf-au" type="date" value={au} min={du} onChange={(e) => e.target.value && setAu(e.target.value)} />
        </div>
      </div>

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
              Chiffres calculés sur {donnees.jours_couverts.length} rapport(s) importé(s) :{' '}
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
