declare module "*.md" {
  export const html: string;
  export const headings: { id: string; text: string; depth: number }[];
}
