/** Jest + React Native Testing Library (ADR-0010 §5). No test talks to a real gateway: HTTP is mocked at axios. */
module.exports = {
  preset: 'jest-expo',
  setupFilesAfterEnv: ['<rootDir>/jest.setup.ts'],
  // The first render of a big screen (create, anim) loads NativeWind + lucide cold: with every worker busy
  // (make check runs pytest alongside) it can pass the default 5 s on a slower machine — not a hang.
  testTimeout: 30000,
  testMatch: ['<rootDir>/src/**/__tests__/**/*.test.{ts,tsx}', '<rootDir>/app/**/__tests__/**/*.test.{ts,tsx}'],
  moduleNameMapper: {
    '^@/(.*)$': '<rootDir>/src/$1',
    // lucide 1.x gives Jest its .mjs build (export condition "react-native"); tests use its CommonJS build
    '^lucide-react-native$': '<rootDir>/node_modules/lucide-react-native/dist/cjs/lucide-react-native.js',
  },
  transformIgnorePatterns: [
    'node_modules/(?!((jest-)?react-native|@react-native(-community)?|expo(nent)?|@expo(nent)?/.*|@expo-google-fonts/.*|react-navigation|@react-navigation/.*|@shopify/flash-list|lucide-react-native|nativewind|react-native-css-interop|react-native-svg))',
  ],
};
