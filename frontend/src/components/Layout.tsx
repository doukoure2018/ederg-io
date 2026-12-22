import { NavLink, Outlet } from 'react-router-dom'
import { LIBELLE_ROLE } from '../api'
import { useAuth } from '../auth'

export default function Layout() {
  const { utilisateur, deconnecter } = useAuth()
  if (!utilisateur) return null

  return (
    <div className="coquille">
      <header className="entete">
        <NavLink to="/" className="marque">
          <img src="/icone.svg" alt="" width="28" height="28" />
          EDERG Stock
        </NavLink>
        <nav className="navigation" aria-label="Navigation principale">
          <NavLink to="/" end>
            Accueil
          </NavLink>
          <NavLink to="/commandes">Commandes</NavLink>
          {utilisateur.role !== 'SUIVI_ENTREPOT' && (
            <>
              <NavLink to="/entrepots">Entrepôts</NavLink>
              <NavLink to="/points-de-vente">Points de vente</NavLink>
              <NavLink to="/rapports">Rapports</NavLink>
              <NavLink to="/ecarts">Écarts</NavLink>
            </>
          )}
          {utilisateur.role === 'ADMIN' && <NavLink to="/utilisateurs">Utilisateurs</NavLink>}
        </nav>
        <div className="compte">
          <div className="compte-identite">
            <strong>{utilisateur.nom}</strong>
            <span>{LIBELLE_ROLE[utilisateur.role]}</span>
          </div>
          <NavLink to="/mot-de-passe" className="bouton discret petit">
            Mot de passe
          </NavLink>
          <button className="bouton discret petit" onClick={deconnecter}>
            Déconnexion
          </button>
        </div>
      </header>
      <main className="contenu">
        <Outlet />
      </main>
    </div>
  )
}
