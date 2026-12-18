// Asset URL resolution for image scenes.
//
// In study sessions, assets come from the server's read-only /api/assets/<domain>/<file> endpoint.
// In /kit (local content preview), authors can load local files or a folder into memory via object URLs so
// photographs and PNG exhibits never leave the browser.

import { createContext, useContext } from "react";

export type AssetResolver = (filename: string) => string;

const AssetContext = createContext<AssetResolver>((filename) => filename);

export const AssetProvider = AssetContext.Provider;

export function useAssetResolver(): AssetResolver {
  return useContext(AssetContext);
}

export function useAssetUrl(filename: string | undefined): string | null {
  const resolve = useContext(AssetContext);
  if (!filename) return null;
  return resolve(filename);
}

export function domainAssetResolver(domain: string | undefined, localMap?: Map<string, string>): AssetResolver {
  return (filename: string) => {
    const local = localMap?.get(filename);
    if (local) return local;
    if (!domain) return filename;
    return `/api/assets/${encodeURIComponent(domain)}/${encodeURIComponent(filename)}`;
  };
}
