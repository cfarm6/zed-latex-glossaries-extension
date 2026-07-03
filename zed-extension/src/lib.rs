use zed_extension_api::{self as zed, settings::LspSettings};

struct DissertationGlossarySnippetsExtension;

const LANGUAGE_SERVER_ID: &str = "latex-glossary-lsp";
const LANGUAGE_SERVER_BINARY: &str = "latex-glossary-lsp";

impl zed::Extension for DissertationGlossarySnippetsExtension {
    fn new() -> Self {
        Self
    }

    fn language_server_command(
        &mut self,
        language_server_id: &zed::LanguageServerId,
        worktree: &zed::Worktree,
    ) -> zed::Result<zed::Command> {
        if language_server_id.as_ref() != LANGUAGE_SERVER_ID {
            return Err(format!("unknown language server: {language_server_id}"));
        }

        let Some(command) = worktree.which(LANGUAGE_SERVER_BINARY) else {
            return Err(format!(
                "{LANGUAGE_SERVER_BINARY} was not found on PATH. Install it with: uv tool install 'git+https://github.com/cfarm6/zed-latex-glossaries-extension.git#subdirectory=tools/latex-glossary-lsp'"
            ));
        };

        Ok(zed::Command {
            command,
            args: Vec::new(),
            env: Vec::new(),
        })
    }

    fn language_server_initialization_options(
        &mut self,
        language_server_id: &zed::LanguageServerId,
        worktree: &zed::Worktree,
    ) -> zed::Result<Option<zed::serde_json::Value>> {
        if language_server_id.as_ref() != LANGUAGE_SERVER_ID {
            return Err(format!("unknown language server: {language_server_id}"));
        }

        Ok(
            LspSettings::for_worktree(language_server_id.as_ref(), worktree)?
                .initialization_options,
        )
    }

    fn language_server_workspace_configuration(
        &mut self,
        language_server_id: &zed::LanguageServerId,
        worktree: &zed::Worktree,
    ) -> zed::Result<Option<zed::serde_json::Value>> {
        if language_server_id.as_ref() != LANGUAGE_SERVER_ID {
            return Err(format!("unknown language server: {language_server_id}"));
        }

        Ok(LspSettings::for_worktree(language_server_id.as_ref(), worktree)?.settings)
    }
}

zed::register_extension!(DissertationGlossarySnippetsExtension);
