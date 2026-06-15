export const camelCase = (str: string): string =>
  str
    .replace(/[-_]([a-z])/g, (g) => g[1].toUpperCase())
    .replace(/(?:^\w|[A-Z]|\b\w)/g, (word, index) =>
      index === 0 ? word.toLowerCase() : word.toUpperCase(),
    )
    .replace(/\s+/g, '');

export const urlify = (text = ''): string => {
  const urlRegex = /(https?:\/\/[^\s]+)/g;
  return text.replace(urlRegex, (url) => `<a href="${url}">${url}</a>`);
};

export const queryStringify = (obj: any): string =>
  `?${new URLSearchParams(obj).toString()}`;
