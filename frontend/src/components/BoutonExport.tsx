import { useState } from 'react'
import { messageErreur, telecharger } from '../api'

/** Télécharge un export Excel. L'erreur éventuelle s'affiche à la place du libellé. */
export default function BoutonExport({ chemin, libelle = 'Exporter (Excel)' }: { chemin: string; libelle?: string }) {
  const [etat, setEtat] = useState<'repos' | 'envoi' | string>('repos')

  async function exporter() {
    setEtat('envoi')
    try {
      await telecharger(chemin)
      setEtat('repos')
    } catch (e) {
      setEtat(messageErreur(e))
    }
  }

  return (
    <button type="button" className="bouton discret" disabled={etat === 'envoi'} onClick={exporter}>
      {etat === 'repos' ? libelle : etat === 'envoi' ? 'Préparation…' : etat}
    </button>
  )
}
