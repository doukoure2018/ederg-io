import { Navigate, Route, Routes } from 'react-router-dom'
import { droits } from './api'
import { useAuth } from './auth'
import Layout from './components/Layout'
import Accueil from './pages/Accueil'
import Commande from './pages/Commande'
import Commandes from './pages/Commandes'
import CodePin from './pages/CodePin'
import Connexion from './pages/Connexion'
import CreerPin from './pages/CreerPin'
import Ecarts from './pages/Ecarts'
import Entrepot from './pages/Entrepot'
import Entrepots from './pages/Entrepots'
import MotDePasse from './pages/MotDePasse'
import PointDeVente from './pages/PointDeVente'
import Decodeurs from './pages/Decodeurs'
import Performances from './pages/Performances'
import SuiviMensuel from './pages/SuiviMensuel'
import PointsDeVente from './pages/PointsDeVente'
import Rapport from './pages/Rapport'
import Rapports from './pages/Rapports'
import Utilisateurs from './pages/Utilisateurs'

export default function App() {
  const { utilisateur, chargement, pinPropose } = useAuth()

  if (chargement) return <div className="plein-ecran muet">Chargement…</div>
  if (!utilisateur) return <Connexion />
  // Mot de passe temporaire : rien d'autre n'est accessible tant qu'il n'est pas remplacé.
  if (utilisateur.doit_changer_mot_de_passe) return <MotDePasse impose />

  if (pinPropose) return <CreerPin />

  const d = droits(utilisateur.role)

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Accueil />} />
        <Route path="mot-de-passe" element={<MotDePasse />} />
        <Route path="code-pin" element={<CodePin />} />
        {/* Vus par tous les profils. */}
        <Route path="ecarts" element={<Ecarts />} />
        <Route path="performances" element={<Performances />} />
        <Route path="suivi-mensuel" element={<SuiviMensuel />} />
        <Route path="entrepots" element={<Entrepots />} />
        <Route path="entrepots/:id" element={<Entrepot />} />
        {d.commandes && (
          <>
            <Route path="commandes" element={<Commandes />} />
            <Route path="commandes/:id" element={<Commande />} />
          </>
        )}
        {d.reseau && (
          <>
            <Route path="points-de-vente" element={<PointsDeVente />} />
            <Route path="points-de-vente/:id" element={<PointDeVente />} />
            <Route path="rapports" element={<Rapports />} />
            <Route path="rapports/:id" element={<Rapport />} />
          </>
        )}
        {d.stock && <Route path="decodeurs" element={<Decodeurs />} />}
        {d.utilisateurs && <Route path="utilisateurs" element={<Utilisateurs />} />}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
