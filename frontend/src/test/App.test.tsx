import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import App from "../App";
import { createSession, getHealth, getSessionSummary, getVoiceStatus, sendMessage } from "../services/api";
import type { SessionInfo, VoiceEngineStatus } from "../types";

vi.mock("../services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/api")>()),
  createSession: vi.fn(), getHealth: vi.fn(), getSessionSummary: vi.fn(),
  getVoiceStatus: vi.fn(), sendMessage: vi.fn(),
}));

it("intègre les quatre langues, les scénarios, les sources, la voix et le bilan dans la nouvelle interface", async () => {
  window.localStorage.clear();
  const timestamp = "2027-01-01T10:00:00Z";
  const session: SessionInfo = {
    session_id: "session-one", language: "FR", current_state: "S0_WELCOME",
    created_at: timestamp, expires_at: "2027-01-01T11:00:00Z",
  };
  vi.mocked(createSession).mockResolvedValue(session);
  vi.mocked(getHealth).mockResolvedValue({
    status: "healthy", version: "1.0.0", environment: "test",
    services: {api:"available",ollama:"available",qdrant:"available"},
    ollama_model:"qwen2.5:7b",collection:"demo",timestamp,
  });
  const engine: VoiceEngineStatus = {available:true,enabled:true,provider:"local",languages:["FR","AR","DARIJA","EN"]};
  vi.mocked(getVoiceStatus).mockResolvedValue({stt:engine,tts:engine,max_audio_seconds:60,max_upload_bytes:100000});
  vi.mocked(getSessionSummary).mockResolvedValue({...session,observations:[{field:"reported_symptom",value:"burned hand",status:"KNOWN"}],message_count:1,last_category:"BURN",last_language:"EN"});
  vi.mocked(sendMessage).mockResolvedValue({
    session_id:session.session_id,state:"S4_RESPONSE",language:"EN",
    classification:{category:"BURN",language:"EN",confidence:.9,observations:[],uncertainty:false,clarification_required:false},
    classification_source:"LLM",confidence:.9,uncertainty:false,clarification_required:false,
    source_type:"RETRIEVED_DEMO",step_number:2,step_count:4,requires_answer:true,assistant_message:"Fictional demonstration response.",
    document:{document_id:"DEMO-EN",scenario:"BURN",language:"EN",version:"2.0",status:"APPROVED_DEMO",source:"https://www.redcross.org.uk/first-aid/learn-first-aid/burns",content:"Fictional demo fiche.",approved_at:timestamp},
    retrieval_score:.87,fallback_reason:null,heuristic_hint:null,prompt_injection_suspected:false,
    disclaimer:"Academic prototype only.",states_visited:["S0_WELCOME","S5_END"],timestamp,session_expires_at:session.expires_at,
  });
  Object.defineProperty(Element.prototype, "scrollIntoView", {configurable:true,value:vi.fn()});
  render(<App />);
  const nav=screen.getByRole("complementary",{name:"Navigation et historique des conversations"});
  await waitFor(()=>expect(within(nav).getByRole("button",{name:"EN"})).toBeEnabled());
  for(const lang of ["FR","AR","Darija","EN","Auto"]) expect(within(nav).getByRole("button",{name:lang})).toBeInTheDocument();
  fireEvent.click(within(nav).getByRole("button",{name:"EN"}));
  fireEvent.click(screen.getByRole("button",{name:"Voir les 10 scénarios"}));
  expect(screen.getByRole("button",{name:/^Chest pain/})).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:/^Burn /}));
  expect(await screen.findByRole("button",{name:"Yes"})).toBeEnabled();
  expect(screen.getByRole("button",{name:"Unsure"})).toBeEnabled();
  expect(screen.queryByRole("button",{name:"Done"})).not.toBeInTheDocument();
  await screen.findByText("Fictional demonstration response.");
  expect(sendMessage).toHaveBeenCalledWith(session.session_id,expect.any(String),"EN",expect.any(AbortSignal));
  expect(screen.getByRole("button",{name:"Écouter"})).toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Parler"})).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Voir la source DEMO-EN"}));
  const source=screen.getByRole("dialog",{name:"Source DEMO-EN"});
  expect(within(source).getByRole("link",{name:/British Red Cross/})).toBeInTheDocument();
  fireEvent.keyDown(window,{key:"Escape"});
  fireEvent.click(screen.getByRole("button",{name:"Bilan"}));
  const handover=screen.getByRole("dialog",{name:"Bilan et localisation"});
  expect(within(handover).getByRole("button",{name:"Autoriser et utiliser ma position"})).toBeInTheDocument();
  expect(await within(handover).findByText(/burned hand/)).toBeInTheDocument();
  expect(within(handover).getByRole("button",{name:"Copier le bilan"})).toBeInTheDocument();
});
