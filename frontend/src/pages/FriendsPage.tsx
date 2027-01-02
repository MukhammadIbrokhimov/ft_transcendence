import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  addFriend,
  getFriends,
  removeFriend,
  searchUsers,
  type Friend,
  type PublicUser,
} from "../api/friends";
import { subscribeToNotifications } from "../api/notifications";

const FriendsPage = () => {
  const { t } = useTranslation();
  const [friends, setFriends] = useState<Friend[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [actionFailed, setActionFailed] = useState(false);
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<PublicUser[] | null>(null);

  useEffect(() => {
    const load = () =>
      getFriends()
        .then((loaded) => {
          setFriends(loaded);
          setLoadFailed(false);
        })
        .catch(() => setLoadFailed(true));
    const stop = subscribeToNotifications((message) => {
      if (message.type === "reconnected") {
        load();
      } else if (message.type === "presence") {
        const { user_id, online } = message.data;
        setFriends((current) => {
          if (current === null) {
            return null;
          }
          return current.map((friend) => (friend.id === user_id ? { ...friend, online } : friend));
        });
      }
    });
    load();

    return stop;
  }, []);

  const handleRemove = (userId: number) => {
    setActionFailed(false);
    removeFriend(userId)
      .then(() =>
        setFriends((current) => {
          if (current === null) {
            return null;
          }
          return current.filter((friend) => friend.id !== userId);
        }),
      )
      .catch(() => setActionFailed(true));
  };

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setActionFailed(false);
    searchUsers(search)
      .then((found) => setResults(found))
      .catch(() => setActionFailed(true));
  };

  const handleAdd = (userId: number) => {
    setActionFailed(false);
    addFriend(userId)
      .then(() => getFriends())
      .then((loaded) => {
        setFriends(loaded);
        setLoadFailed(false);
      })
      .catch(() => setActionFailed(true));
  };

  const isFriend = (userId: number) =>
    friends !== null && friends.some((friend) => friend.id === userId);

  return (
    <div className="flex flex-col gap-6 max-w-xl">
      <h1 className="text-2xl font-bold">{t("pages.friends.title")}</h1>
      {actionFailed && (
        <p className="text-sm text-red-500" role="alert">
          {t("validation.genericError")}
        </p>
      )}

      <form onSubmit={handleSearch} className="flex gap-2">
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          aria-label={t("pages.friends.searchLabel")}
          placeholder={t("pages.friends.searchLabel")}
          className="flex-1 bg-background text-text border border-border rounded-lg px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="bg-primary text-background text-sm font-medium px-3 py-1 rounded-lg hover:bg-primary/80"
        >
          {t("pages.friends.search")}
        </button>
      </form>

      {results !== null && (
        <section aria-label={t("pages.friends.results")}>
          {results.length === 0 ? (
            <p>{t("pages.friends.noResults")}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {results.map((user) => (
                <li key={user.id} className="flex items-center gap-3">
                  <img src={user.avatar} alt="" className="w-8 h-8 rounded-full object-cover" />
                  <span className="flex-1">
                    {user.display_name} <span className="text-sm opacity-70">@{user.username}</span>
                  </span>
                  {isFriend(user.id) ? (
                    <span className="text-sm opacity-70">{t("pages.friends.alreadyFriend")}</span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleAdd(user.id)}
                      className="bg-primary text-background text-sm font-medium px-3 py-1 rounded-lg hover:bg-primary/80"
                      aria-label={t("pages.friends.addUser", { name: user.display_name })}
                    >
                      {t("pages.friends.add")}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <section aria-label={t("pages.friends.listLabel")}>
        {loadFailed ? (
          <p role="alert">{t("pages.friends.loadFailed")}</p>
        ) : friends === null ? (
          <p>{t("common.loading")}</p>
        ) : friends.length === 0 ? (
          <p>{t("pages.friends.noFriends")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {friends.map((friend) => (
              <li key={friend.id} className="flex items-center gap-3">
                <img src={friend.avatar} alt="" className="w-10 h-10 rounded-full object-cover" />
                <span className="flex-1">
                  <strong>{friend.display_name}</strong>{" "}
                  <span className="text-sm opacity-70">@{friend.username}</span>
                </span>
                <span
                  className={`w-3 h-3 rounded-full ${friend.online ? "bg-green-500" : "bg-gray-400"}`}
                  aria-hidden="true"
                />
                <span className="text-sm">
                  {friend.online ? t("pages.friends.online") : t("pages.friends.offline")}
                </span>
                <button
                  type="button"
                  onClick={() => handleRemove(friend.id)}
                  className="bg-primary text-background text-sm font-medium px-3 py-1 rounded-lg hover:bg-primary/80"
                  aria-label={t("pages.friends.removeUser", { name: friend.display_name })}
                >
                  {t("pages.friends.remove")}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
};

export default FriendsPage;
