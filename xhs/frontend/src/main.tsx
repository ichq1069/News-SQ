import React from "react";
import ReactDOM from "react-dom/client";

import { AppProviders } from "./app/providers";
import { AppRouter } from "./app/router";
import { ImageLoadingWatcher } from "./app/image-loading";
import { initWebVitals } from "./app/web-vitals";
import "./global.css";

initWebVitals();

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <AppProviders>
      <ImageLoadingWatcher />
      <AppRouter />
    </AppProviders>
  </React.StrictMode>
);
