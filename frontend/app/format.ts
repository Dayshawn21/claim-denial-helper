// Title case for plain-language display values ("not recorded" -> "Not Recorded").
// Short joining words stay lowercase unless they come first. Identifiers such as
// model ids, codes and timestamps must not go through this.

const SMALL = new Set(["a", "an", "and", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to"]);

export function titleCase(text: string): string {
  return text
    .split(" ")
    .map((word, i) =>
      i > 0 && SMALL.has(word.toLowerCase()) ? word.toLowerCase() : word.charAt(0).toUpperCase() + word.slice(1),
    )
    .join(" ");
}
