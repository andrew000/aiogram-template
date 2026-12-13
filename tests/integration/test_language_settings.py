"""A handler on the real database: fakes for Telegram, `env.uow_factory` for storage."""

from __future__ import annotations

import pytest

from handlers.cbs.language_settings.main import language_selected_cb
from handlers.cbs.start import GOTOStartCB
from storages.redis.user import UserSettingsRD
from tests.helpers import make_callback, make_i18n
from utils.callback_datas import PossibleLanguages, SelectLanguageCB
lazy from tests.integration.conftest import Env

pytestmark = pytest.mark.integration


async def test_language_is_saved_and_applied(env: Env) -> None:
    user = env.tg_user()
    async with env.uow_factory() as uow:
        await uow.users.get_or_create(user, None)
    callback_data = SelectLanguageCB(language=PossibleLanguages.uk)
    cb, i18n = make_callback(data=callback_data.pack(), from_user=user), make_i18n()

    await language_selected_cb(cb, callback_data, i18n, env.uow_factory)

    async with env.uow_factory() as uow:
        settings = await uow.users.get_settings(user.id)
    assert settings is not None
    assert settings.language_code == "uk"
    # The cached settings are dropped, the next update reads the new language
    assert await UserSettingsRD.get(env.redis, user.id) is None
    i18n.set_locale.assert_awaited_once_with("uk")
    markup = cb.message.edit_text.await_args.kwargs["reply_markup"]
    assert markup.inline_keyboard[0][0].callback_data == GOTOStartCB().pack()
