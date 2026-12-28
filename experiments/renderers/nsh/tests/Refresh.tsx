// The form changes by itself once a certain text is stored, so no button takes the focus.
import { mount, signal } from "nsh";
import { Window } from "nsh/desktop";
import type { Form } from "experiment-nsh";
import { Fieldroom } from "fieldroom-nsh";
import { Inspection } from "../src/Inspection";

const RESULT = {
  key: "result", kind: "choice", label: "Result", required: true, maxLength: undefined,
  options: [{ value: "pass", label: "Pass" }, { value: "repair", label: "Needs repair" }],
};
const NOTES = { key: "notes", kind: "text", label: "Notes", required: false, options: [], maxLength: 1000 };
const A = { revision: "A", operationVersion: 1, title: "Equipment inspection", fields: [RESULT, NOTES] } as Form;
const B = {
  ...A, revision: "B",
  fields: [
    { ...NOTES, label: "Technician notes" },
    { ...RESULT, options: [...RESULT.options, { value: "inaccessible", label: "Unable to access" }] },
  ],
} as Form;

function App() {
  const form = signal<Form>(A);
  Fieldroom.observeDraft("refresh", ({ draft }) => {
    const answers = draft?.answers as { values?: { notes?: string } } | undefined;
    if (answers?.values?.notes === "Replace belt") form.set(B);
  });
  return <Inspection jobId="refresh" form={form()} />;
}

mount(() => <Window id="main">{App}</Window>);
