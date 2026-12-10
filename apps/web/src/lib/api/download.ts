import { config } from '../../config';
import { readError } from '@careerline/shared';

// Downloads a file the API serves to the signed-in account (a CSV, an image) and saves it
// under the API's file name, or `fallbackName` when it gives none
export const downloadFile = async (path: string, fallbackName: string) => {
  const address = `${config.apiUrl.replace(/\/+$/, '')}/${path.replace(/^\/+/, '')}`;
  const response = await fetch(address, { credentials: 'include' });
  if (!response.ok) throw await readError(response);
  const disposition = response.headers.get('content-disposition') ?? '';
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
};
