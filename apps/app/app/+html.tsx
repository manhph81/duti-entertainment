// Root HTML of every page rendered at build time (web, `output: "static"`, ADR-0034 §6). Runs only in Node at build:
// no window, no storage, no /api here. Dark by default like the old ui/index.html.
// SDK 58: the JS bundle, CSS and react-native-web styles come in headNodes / bodyNodes; a custom root must render
// them or the page never hydrates and has no styles.
import { ScrollViewStyleReset, useServerDocumentContext } from 'expo-router/html';
import type { PropsWithChildren } from 'react';

export default function Root({ children }: PropsWithChildren) {
  const { htmlAttributes, bodyAttributes, headNodes, bodyNodes } = useServerDocumentContext();
  return (
    <html {...htmlAttributes} lang="vi" className="dark">
      <head>
        <meta charSet="utf-8" />
        <meta httpEquiv="X-UA-Compatible" content="IE=edge" />
        <meta name="viewport" content="width=device-width, initial-scale=1, shrink-to-fit=no" />
        <meta name="robots" content="noindex" />
        <title>Duti Studio</title>
        <ScrollViewStyleReset />
        {headNodes}
      </head>
      <body {...bodyAttributes}>
        {children}
        {bodyNodes}
      </body>
    </html>
  );
}
