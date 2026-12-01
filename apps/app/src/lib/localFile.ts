// A file on the phone (document picker cache, a recording) read into a Blob with a name, so the upload code is the same
// as on the web (PUT application/octet-stream through src/api).

/** Blob & {name} of a file:// URI on this phone */
export async function readLocalFile(uri: string, name: string): Promise<Blob & { name: string }> {
  // a file:// URI read on the phone — not a call to the studio (those stay in src/api/)
  // eslint-disable-next-line no-restricted-globals
  const blob = await (await fetch(uri)).blob();
  return Object.assign(blob, { name });
}
