export function isHostedDemo() {
  return !process.env.INTERNAL_API_URL &&
    (process.env.ECOSIGHT_HOSTED_DEMO === '1' || process.env.VERCEL === '1');
}
