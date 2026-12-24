import Pagine from './Pagination'
import { Link } from 'react-router-dom'
import { formatDate, jour, type Recrutement } from '../api'
import { PastilleEcart } from './BilanImport'

interface Props {
  recrutements: Recrutement[]
  avecRapport?: boolean
  onTraiter?: (r: Recrutement) => void
  onRouvrir?: (r: Recrutement) => void
}

export default function TableRecrutements({ recrutements, avecRapport = false, onTraiter, onRouvrir }: Props) {
  return (
    <Pagine lignes={recrutements}>
{(lignesPage) => (
<div className="tableau-defilant">
      <table className="tableau">
        <thead>
          <tr>
            {avecRapport && <th>Rapport</th>}
            <th>Point de vente</th>
            <th>N° de carte</th>
            <th>Décodeur</th>
            <th>Résultat</th>
            {(onTraiter || onRouvrir) && (
              <th>
                <span className="sr">Actions</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {lignesPage.map((r) => (
            <tr key={r.id}>
              {avecRapport && (
                <td data-libelle="Rapport">
                  <Link to={`/rapports/${r.import_id}`}>{jour(r.date_rapport)}</Link>
                </td>
              )}
              <td data-libelle="Nom">
                {r.pdv ? <Link to={`/points-de-vente/${r.pdv.id}`}>{r.pdv.nom}</Link> : <strong>{r.nomdist}</strong>}
                <div className="muet petit-texte">
                  N° {r.numdist}
                  {!r.pdv && ' · absent de votre liste'}
                </div>
              </td>
              <td data-libelle="N° de carte">
                <code>{r.numcarte}</code>
                <div className="muet petit-texte">Abonné {r.numabo}</div>
              </td>
              <td data-libelle="Décodeur">
                {r.article ?? '—'}
                {r.date_vente && <div className="muet petit-texte">{formatDate.format(new Date(r.date_vente))}</div>}
              </td>
              <td data-libelle="Résultat">
                {r.sur_stock_depart ? (
                  <span className="pastille gris">Vendu sur le stock de départ</span>
                ) : r.avant_stock_depart ? (
                  <span className="pastille gris">Vendu avant le stock de départ</span>
                ) : r.echange && !r.ecart ? (
                  <span className="pastille gris">{r.decodeur_id ? 'Échange — décodeur nu sorti du stock' : 'Échange de décodeur'}</span>
                ) : r.tnt && !r.ecart ? (
                  <span className="pastille gris">{r.decodeur_id ? 'Recrutement TNT — sorti du stock' : 'Recrutement TNT'}</span>
                ) : (
                  <PastilleEcart code={r.ecart} />
                )}
                {r.ecart === 'PDV_DIFFERENT' && r.detenteur && (
                  <div className="muet petit-texte">Détenu par {r.detenteur}</div>
                )}
                {r.traite_le && (
                  <div className="muet petit-texte">
                    Traité{r.traite_par && ` par ${r.traite_par}`} : {r.note}
                  </div>
                )}
              </td>
              {(onTraiter || onRouvrir) && (
                <td className="actions">
                  {r.ecart && !r.traite_le && onTraiter && (
                    <button className="bouton discret petit" onClick={() => onTraiter(r)}>
                      Marquer comme traité
                    </button>
                  )}
                  {r.ecart && r.traite_le && onRouvrir && (
                    <button className="bouton discret petit" onClick={() => onRouvrir(r)}>
                      Rouvrir
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
)}
</Pagine>
  )
}
