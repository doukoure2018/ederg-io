import { Link } from 'react-router-dom'
import { LIBELLE_ROLE } from '../api'
import { useAuth } from '../auth'
import TableauDeBord from '../components/TableauDeBord'

export default function Accueil() {
  const { utilisateur } = useAuth()
  if (!utilisateur) return null
  // La logistique et l'administrateur arrivent sur le tableau de bord.
  if (utilisateur.role !== 'SUIVI_ENTREPOT') return <TableauDeBord />

  return (
    <>
      <h1>Bonjour, {utilisateur.nom}</h1>
      <p className="muet">Profil : {LIBELLE_ROLE[utilisateur.role]}</p>
      <section className="carte">
        <h2>Approvisionnement</h2>
        <p>Ouvrez une commande, scannez les décodeurs demandés, puis envoyez-la à la logistique.</p>
        <Link to="/commandes" className="bouton principal">
          Commandes à préparer
        </Link>
      </section>
    </>
  )
}
