import ts from 'typescript-eslint'
export default ts.config({files:['src/**/*.{ts,tsx}'],languageOptions:{parser:ts.parser},plugins:{'@typescript-eslint':ts.plugin},rules:{'@typescript-eslint/no-unused-vars':'error','no-debugger':'error','no-unreachable':'error'}})
