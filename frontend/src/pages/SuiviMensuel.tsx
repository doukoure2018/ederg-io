import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, COLONNES_MENSUEL, SANS_OBJECTIF, formatDate, formatNombre, messageErreur, type ChiffresMensuels, type CleMensuel, type SuiviMensuel as Suivi } from '../api'
import BoutonExport from '../components/BoutonExport'
import Modale from '../components/Modale'

const moisDe = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
const CE_MOIS = () => moisDe(new Date())

function decaler(mois: string, pas: number) {
  const [a, m] = mois.split('-').map(Number)
  return moisDe(new Date(a, m - 1 + pas, 1))
}

const NOM_MOIS = new Intl.DateTimeFormat('fr-FR', { month: 'long', year: 'numeric' })
const nomMois = (mois: string) => {
  const [a, m] = mois.split('-').map(Number)
  return NOM_MOIS.format(new Date(a, m - 1, 1))
}
const JOUR = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' })
const jourDe = (iso: string) => {
  const [a, m, j] = iso.split('-').map(Number)
  return JOUR.format(new Date(a, m - 1, j))
}

const valeur = (n: number | null | undefined) => (n == null ? '' : formatNombre.format(n))

/** Le tableau du mois : une ligne par jour de rapport, comparé aux objectifs définis par la logistique. */
export default function SuiviMensuel() {
  const [mois, setMois] = useState(CE_MOIS())
  const [suivi, setSuivi] = useState<Suivi | null>(null)
  const [erreur, setErreur] = useState('')
  const [edition, setEdition] = useState(false)
  const [message, setMessage] = useState('')

  const charger = useCallback(async () => {
    try {
      setSuivi(await api<Suivi>(`/api/suivi-mensuel/${mois}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [mois])

  useEffect(() => {
    setSuivi(null)
    setMessage('')
    charger()
  }, [charger])

  const suivis = suivi ? COLONNES_MENSUEL.filter((c) => suivi.objectifs[c.cle] != null) : []
  const enCours = mois === CE_MOIS()
  // Jours qui restent dans le mois en cours, aujourd'hui compris : sert au rythme à tenir.
  const joursRestants = enCours ? new Date(new Date().getFullYear(), new Date().getMonth() + 1, 0).getDate() - new Date().getDate() + 1 : 0
  const manquants = suivi ? suivi.jours.filter((j) => j.chiffres === null).length : 0

  return (
    <>
      <div className="titre-page">
        <h1>Suivi mensuel</h1>
        <div className="actions-titre">
          <BoutonExport chemin={`/api/exports/suivi-mensuel?mois=${mois}`} />
          <button className="bouton principal" onClick={() => setEdition(true)} disabled={!suivi}>
            {suivi?.objectifs_definis ? 'Modifier les objectifs' : 'Définir les objectifs'}
          </button>
        </div>
      </div>
      <p className="muet">
        Les chiffres de chaque jour viennent des rapports Canal+ importés ; les objectifs du mois sont saisis ici par le
        responsable logistique, en début de mois.
      </p>

      <div className="filtres choix-mois">
        <button type="button" className="bouton discret petit" aria-label="Mois précédent" onClick={() => setMois(decaler(mois, -1))}>
          ‹
        </button>
        <input type="month" aria-label="Mois" value={mois} max={CE_MOIS()} onChange={(e) => e.target.value && setMois(e.target.value)} />
        <button type="button" className="bouton discret petit" aria-label="Mois suivant" disabled={enCours} onClick={() => setMois(decaler(mois, 1))}>
          ›
        </button>
        {!enCours && (
          <button type="button" className="lien" onClick={() => setMois(CE_MOIS())}>
            Revenir au mois en cours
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
      {message && (
        <p className="succes" role="status">
          {message}
        </p>
      )}
      {suivi === null && !erreur && <p className="muet">Chargement…</p>}

      {suivi && (
        <>
          {!suivi.objectifs_definis && (
            <p className="alerte ambre" role="status">
              Les objectifs de {nomMois(mois)} ne sont pas encore définis.{' '}
              <button className="lien" onClick={() => setEdition(true)}>
                Définir les objectifs
              </button>
            </p>
          )}

          {suivis.length > 0 && (
            <div className="objectifs-mois">
              {suivis.map((c) => {
                const objectif = suivi.objectifs[c.cle]!
                const realise = suivi.realise[c.cle] ?? 0
                const reste = suivi.reste[c.cle] ?? 0
                const pct = suivi.pourcentage[c.cle] ?? 0
                return (
                  <section key={c.cle} aria-label={c.libelle}>
                    <h2>{c.libelle}</h2>
                    <p className="objectif-chiffre">
                      <strong>{pct} %</strong>
                      <span>
                        {formatNombre.format(realise)} sur {formatNombre.format(objectif)}
                      </span>
                    </p>
                    <div
                      className={`jauge${pct >= 100 ? ' atteinte' : ''}`}
                      role="progressbar"
                      aria-valuenow={Math.min(pct, 100)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label={`${c.libelle} : ${pct} % de l’objectif`}
                    >
                      <i style={{ width: `${Math.min(pct, 100)}%` }} />
                    </div>
                    <p className="muet petit-texte">
                      {reste === 0
                        ? 'Objectif atteint.'
                        : enCours && joursRestants > 0
                          ? `Reste ${formatNombre.format(reste)} : environ ${formatNombre.format(Math.ceil(reste / joursRestants))} par jour sur les ${joursRestants} jour(s) qui restent.`
                          : `Reste ${formatNombre.format(reste)}.`}
                    </p>
                  </section>
                )
              })}
            </div>
          )}

          <p className="muet petit-texte">
            {suivi.jours_importes} jour(s) avec rapport importé
            {manquants > 0 ? `, ${manquants} sans rapport (non comptés)` : ''}. Colonne VAD :{' '}
            {suivi.points_de_vente_vad.length > 0
              ? suivi.points_de_vente_vad.join(', ')
              : 'aucun point de vente n’est marqué VAD (à cocher dans la fiche du point de vente)'}
            .
            {suivi.objectifs_definis && suivi.objectifs_par && suivi.objectifs_le
              ? ` Objectifs saisis par ${suivi.objectifs_par} le ${formatDate.format(new Date(suivi.objectifs_le))}.`
              : ''}
          </p>

          <div className="tableau-defilant">
            <table className="tableau en-grille suivi-mensuel">
              <thead>
                <tr>
                  <th>Désignation</th>
                  {COLONNES_MENSUEL.map((c) => (
                    <th key={c.cle} className="nombre" title={`${c.libelle} (${c.aide})`}>
                      {c.court}
                    </th>
                  ))}
                </tr>
                <tr className="ligne-objectif">
                  <th>Objectif</th>
                  {COLONNES_MENSUEL.map((c) => (
                    <td key={c.cle} className="nombre">
                      {valeur(suivi.objectifs[c.cle])}
                    </td>
                  ))}
                </tr>
              </thead>
              <tbody>
                {suivi.jours.map((j) =>
                  j.chiffres ? (
                    <tr key={j.jour}>
                      <td data-libelle="Jour">
                        <Link to={`/rapports/${j.import_id}`}>{jourDe(j.jour)}</Link>
                      </td>
                      {COLONNES_MENSUEL.map((c) => (
                        <td key={c.cle} data-libelle={c.court} className="nombre">
                          {j.chiffres![c.cle] === 0 ? <span className="muet">0</span> : valeur(j.chiffres![c.cle])}
                        </td>
                      ))}
                    </tr>
                  ) : (
                    <tr key={j.jour} className="jour-sans-rapport">
                      <td data-libelle="Jour">{jourDe(j.jour)}</td>
                      <td colSpan={COLONNES_MENSUEL.length} className="muet">
                        Rapport non importé
                      </td>
                    </tr>
                  ),
                )}
              </tbody>
              <tfoot>
                <tr className="ligne-realise">
                  <td>
                    <strong>Réalisé</strong>
                  </td>
                  {COLONNES_MENSUEL.map((c) => (
                    <td key={c.cle} className="nombre">
                      <strong>{valeur(suivi.realise[c.cle])}</strong>
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>
                    <strong>Reste à réaliser</strong>
                  </td>
                  {COLONNES_MENSUEL.map((c) => (
                    <td key={c.cle} className="nombre">
                      {valeur(suivi.reste[c.cle])}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>
                    <strong>% de l’objectif</strong>
                  </td>
                  {COLONNES_MENSUEL.map((c) => (
                    <td key={c.cle} className="nombre">
                      {suivi.pourcentage[c.cle] != null ? <strong>{suivi.pourcentage[c.cle]} %</strong> : ''}
                    </td>
                  ))}
                </tr>
              </tfoot>
            </table>
          </div>
        </>
      )}

      {edition && suivi && (
        <FormulaireObjectifs
          mois={mois}
          objectifs={suivi.objectifs}
          onFermer={() => setEdition(false)}
          onEnregistre={(nouveau) => {
            setSuivi(nouveau)
            setEdition(false)
            setMessage(`Objectifs de ${nomMois(mois)} enregistrés.`)
          }}
        />
      )}
    </>
  )
}

function FormulaireObjectifs(props: { mois: string; objectifs: ChiffresMensuels; onFermer: () => void; onEnregistre: (s: Suivi) => void }) {
  const [saisie, setSaisie] = useState<Record<CleMensuel, string>>(
    () => Object.fromEntries(COLONNES_MENSUEL.map((c) => [c.cle, props.objectifs[c.cle]?.toString() ?? ''])) as Record<CleMensuel, string>,
  )
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function reprendre() {
    setErreur('')
    try {
      const precedent = await api<Suivi>(`/api/suivi-mensuel/${decaler(props.mois, -1)}`)
      if (!precedent.objectifs_definis) {
        setErreur(`Aucun objectif n’a été défini pour ${nomMois(decaler(props.mois, -1))}.`)
        return
      }
      setSaisie(Object.fromEntries(COLONNES_MENSUEL.map((c) => [c.cle, precedent.objectifs[c.cle]?.toString() ?? ''])) as Record<CleMensuel, string>)
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }

  async function enregistrer(e: FormEvent) {
    e.preventDefault()
    setEnvoi(true)
    setErreur('')
    const corps = Object.fromEntries(
      COLONNES_MENSUEL.map((c) => [c.cle, SANS_OBJECTIF.includes(c.cle) || saisie[c.cle].trim() === '' ? null : Number(saisie[c.cle])]),
    )
    try {
      props.onEnregistre(await api<Suivi>(`/api/suivi-mensuel/${props.mois}/objectifs`, { method: 'PUT', body: corps }))
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={`Objectifs de ${nomMois(props.mois)}`} onFermer={() => (envoi ? undefined : props.onFermer())}>
      <form onSubmit={enregistrer}>
        <p className="muet">
          Saisissez le nombre à atteindre sur le mois entier. Laissez vide une colonne qui n’a pas d’objectif. Les
          échanges de décodeur et les réabonnements VAD sont seulement affichés dans le tableau : ils n’ont pas
          d’objectif.
        </p>
        <div className="grille-objectifs">
          {COLONNES_MENSUEL.filter((c) => !SANS_OBJECTIF.includes(c.cle)).map((c, i) => (
            <label className="champ" key={c.cle}>
              {c.libelle}
              <input
                type="number"
                inputMode="numeric"
                min={0}
                max={10000000}
                step={1}
                value={saisie[c.cle]}
                autoFocus={i === 0}
                placeholder="pas d’objectif"
                onChange={(e) => setSaisie({ ...saisie, [c.cle]: e.target.value })}
              />
              <span className="aide">{c.aide}</span>
            </label>
          ))}
        </div>
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" disabled={envoi} onClick={reprendre}>
            Reprendre ceux du mois dernier
          </button>
          <button type="button" className="bouton discret" disabled={envoi} onClick={props.onFermer}>
            Annuler
          </button>
          <button className="bouton principal" disabled={envoi}>
            {envoi ? 'Enregistrement…' : 'Enregistrer les objectifs'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
