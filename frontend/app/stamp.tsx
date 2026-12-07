// A saved-run timestamp, shortened to minutes for reading. Only UTC values are
// shortened; anything else is shown exactly as stored. The full value stays in
// the <time> element and its title.

const UTC = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|\+00:00)$/;

export function Stamp({ ts }: { ts: string }) {
  const m = UTC.exec(ts);
  return (
    <time dateTime={ts} title={ts} className="carbon">
      {m ? `${m[1]} ${m[2]} UTC` : ts}
    </time>
  );
}
