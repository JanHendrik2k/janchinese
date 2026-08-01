import { Check, Coffee, ExternalLink, X } from "lucide-react";
import { useEffect, useRef } from "react";

const KOFI_URL = "https://ko-fi.com/janchinese";

interface SupportDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onDonate: () => void;
}

export default function SupportDialog({ isOpen, onClose, onDonate }: SupportDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }

    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  return (
    <dialog
      ref={dialogRef}
      className="support-dialog"
      aria-labelledby="support-dialog-title"
      aria-describedby="support-dialog-description"
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          event.currentTarget.close();
        }
      }}
    >
      <div className="support-dialog-card">
        <button
          className="support-dialog-close"
          type="button"
          aria-label="Close support message"
          onClick={() => dialogRef.current?.close()}
        >
          <X size={18} aria-hidden="true" />
        </button>

        <div className="support-dialog-heading">
          <span className="support-dialog-seal" aria-hidden="true">谢</span>
          <div>
            <div className="support-dialog-status" role="status">
              <Check size={14} aria-hidden="true" />
              Download started
            </div>
            <p className="eyebrow">Independent &amp; free</p>
            <h2 id="support-dialog-title">Support the project</h2>
          </div>
        </div>

        <p id="support-dialog-description" className="support-dialog-copy">
          JanChinese is free to use, with no ads or sign-in. If it makes practice a little easier, a small contribution helps cover hosting and keeps new learning tools coming.
        </p>

        <div className="support-dialog-actions">
          <a
            className="support-dialog-donate"
            href={KOFI_URL}
            target="_blank"
            rel="noopener noreferrer"
            onClick={onDonate}
          >
            <Coffee size={17} aria-hidden="true" />
            Support Me
            <ExternalLink size={15} aria-hidden="true" />
          </a>
          <button className="support-dialog-later" type="button" onClick={() => dialogRef.current?.close()}>
            Maybe later
          </button>
        </div>

        <p className="support-dialog-thanks">Thank you for learning with it.</p>
      </div>
    </dialog>
  );
}
