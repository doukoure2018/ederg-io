import { useEffect, useRef, type ReactNode } from 'react'

interface Props {
  titre: string
  onFermer: () => void
  large?: boolean
  children: ReactNode
}

/** Fenêtre modale native : gère le focus, la touche Échap et l'arrière-plan inerte. */
export default function Modale({ titre, onFermer, large = false, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialogue = ref.current
    if (dialogue && !dialogue.open) dialogue.showModal()
    return () => dialogue?.close()
  }, [])

  return (
    <dialog
      ref={ref}
      className={large ? 'modale large' : 'modale'}
      aria-labelledby="titre-modale"
      onCancel={(e) => {
        e.preventDefault()
        onFermer()
      }}
    >
      <div className="modale-entete">
        <h2 id="titre-modale">{titre}</h2>
        <button className="bouton discret petit" onClick={onFermer} aria-label="Fermer">
          ✕
        </button>
      </div>
      {children}
    </dialog>
  )
}
