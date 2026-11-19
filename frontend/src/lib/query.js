import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (n, e) => n < 1 && !(e?.status >= 400 && e?.status < 500),
      staleTime: 15000,
      refetchOnWindowFocus: false,
    },
  },
});
