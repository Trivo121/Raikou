import { useEffect } from 'react';

/** Names the browser tab after the page, so several open Raikou tabs can be told apart. */
export function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · Raikou` : 'Raikou';
  }, [title]);
}
