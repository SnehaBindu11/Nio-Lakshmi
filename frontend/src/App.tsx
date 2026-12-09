import NioLakshmiChat from "./components/NioLakshmiChat";

/** Development host page. The embeddable widget and its separate host-page test come in Phase 10. */
export default function App() {
  return (
    <main className="min-h-screen bg-slate-100 p-6 text-slate-800">
      <h1 className="text-2xl font-semibold">Nio Lakshmi: development page</h1>
      <p className="mt-2 max-w-prose">Use the round button at the bottom right to open the chatbot.</p>
      <NioLakshmiChat />
    </main>
  );
}
