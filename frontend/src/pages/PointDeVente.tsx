import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  api,
  formatDate,
  formatNombre,
  jour,
  messageErreur,
  type Decodeur,
  type PointDeVente as PointDeVenteType,
} from '../api'

import BoutonExport from '../components/BoutonExport'

const TAILLE = 50

/** Stock d'un point de vente : les décodeurs qu'il détient, et ceux qu'il a vendus. */
export default function PointDeVente() {
  const { id } = useParams()
  const [pdv, setPdv] = useState<PointDeVenteType | null>(null)
  const [etat, setEtat] = useState<'CHEZ_PDV' | 'VENDU'>('CHEZ_PDV')
  const [page, setPage] = useState(1)
  const [resultat, setResultat] = useState<{ total: number; elements: Decodeur[] } | null>(null)
  const [erreur, setErreur] = useState('')

  const charger = useCallback(async () => {
    try {
      const [liste, decodeurs] = await Promise.all([
        api<PointDeVenteType[]>('/api/points-de-vente'),
        api<{ total: number; elements: Decodeur[] }>(
          `/api/decodeurs?pdv_id=${id}&etat=${etat}&page=${page}&taille=${TAILLE}`,
        ),
      ])
      const trouve = liste.find((p) => p.id === Number(id)) ?? null
      setPdv(trouve)
      setResultat(decodeurs)
      setErreur(trouve ? '' : 'Ce point de vente n’existe pas.')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [id, etat, page])

  useEffect(() => {
    charger()
  }, [charger])

  const pages = resultat ? Math.max(1, Math.ceil(resultat.total / TAILLE)) : 1

  return (
    <>
      <p className="fil">
        <Link to="/points-de-vente">← Tous les points de vente</Link>
      </p>
      <h1>{pdv?.nom ?? 'Point de vente'}</h1>
      {pdv && (
        <>
          <p className="muet">
            {pdv.numero ? `N° ${pdv.numero}` : 'Sans numéro Canal+'}
            {pdv.localite && ` · ${pdv.localite}`}
            {!pdv.actif && ' · désactivé'}
          </p>
          <dl className="chiffres">
            <div>
              <dt>Stock actuel</dt>
              <dd>{formatNombre.format(pdv.stock)}</dd>
            </div>
            <div>
              <dt>dont suivis par numéro</dt>
              <dd>{formatNombre.format(pdv.stock - pdv.sans_numero)}</dd>
            </div>
            <div>
              <dt>dont stock de départ</dt>
              <dd>{formatNombre.format(pdv.sans_numero)}</dd>
            </div>
            <div>
              <dt>Vendus</dt>
              <dd>{formatNombre.format(pdv.vendus)}</dd>
            </div>
          </dl>
          {pdv.stock_depart_le && (
            <p className="muet petit-texte">
              Stock de départ : {formatNombre.format(pdv.stock_depart)} décodeurs au {jour(pdv.stock_depart_le)}, sans
              numéros. Chaque vente du rapport Canal+ dont la carte n’est pas connue du système en retire un. La liste
              ci-dessous ne montre que les décodeurs suivis par numéro.
            </p>
          )}
        </>
      )}

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}

      <div className="filtres">
        <select
          aria-label="Décodeurs affichés"
          value={etat}
          onChange={(e) => {
            setEtat(e.target.value as 'CHEZ_PDV' | 'VENDU')
            setPage(1)
          }}
        >
          <option value="CHEZ_PDV">Décodeurs en stock</option>
          <option value="VENDU">Décodeurs vendus</option>
        </select>
        <BoutonExport chemin={`/api/exports/decodeurs?pdv_id=${id}`} />
      </div>

      {resultat !== null && resultat.total === 0 && (
        <p className="muet vide">
          {etat === 'CHEZ_PDV'
            ? 'Ce point de vente ne détient aucun décodeur enregistré.'
            : 'Aucune vente rapprochée pour ce point de vente.'}
        </p>
      )}
      {resultat !== null && resultat.total > 0 && (
        <>
          <div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Numéro</th>
                  <th>N° de carte</th>
                  <th>{etat === 'VENDU' ? 'Vendu le' : 'Depuis le'}</th>
                </tr>
              </thead>
              <tbody>
                {resultat.elements.map((d) => (
                  <tr key={d.id}>
                    <td data-libelle="Nom">
                      <code>{d.numero}</code>
                    </td>
                    <td data-libelle="N° de carte">{d.numero_carte ? <code>{d.numero_carte}</code> : '—'}</td>
                    <td data-libelle={etat === 'VENDU' ? 'Vendu le' : 'Depuis le'}>
                      {formatDate.format(new Date(d.modifie_le))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pagination">
            <span className="muet">
              {formatNombre.format(resultat.total)} décodeur{resultat.total > 1 ? 's' : ''} · page {page} sur {pages}
            </span>
            <div className="rangee">
              <button className="bouton discret petit" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Précédent
              </button>
              <button className="bouton discret petit" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Suivant
              </button>
            </div>
          </div>
        </>
      )}
    </>
  )
}
