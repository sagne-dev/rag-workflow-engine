const LOST = "The connection was lost during the upload.";

/**
 * Uploads one file. XMLHttpRequest, because fetch cannot report upload progress.
 * Rejects with a message for the user.
 */
export function uploadFile(
  slug: string,
  file: File,
  onProgress: (share: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `/api/o/${encodeURIComponent(slug)}/documents`);
    request.responseType = "json";
    request.upload.onprogress = ({ lengthComputable, loaded, total }) => {
      if (lengthComputable) onProgress(loaded / total);
    };
    request.onload = () => {
      if (request.status === 200) return resolve();
      const reply = request.response as { error?: unknown } | null;
      reject(new Error(typeof reply?.error === "string" ? reply.error : LOST));
    };
    request.onerror = () => reject(new Error(LOST));
    const form = new FormData();
    form.append("file", file);
    request.send(form);
  });
}
