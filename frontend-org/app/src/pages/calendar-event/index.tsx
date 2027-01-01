import styles from "./styles.module.css";
import {
  Typography,
  Link,
  ListItem,
  List,
  ListItemText,
  Card,
  Stack,
  Button,
  useTheme,
  useMediaQuery,
} from "@mui/material";
import * as React from "react";
import { useTranslation } from "react-i18next";
import {
  apiEventPage,
  apiMembershipList,
  apiUserFamily,
  apiPaymentEntityMe,
} from "../../api";
import { Module } from "../../enums";
import markdown from "@wcj/markdown-to-html";
import PageBase from "../../components/PageBase/PageBase";
import { useAppContext } from "../../components/AppContext/AppContext";
import PageImageHero from "../../components/PageImageHero/PageImageHero";
import FormEventPrices from "../../components/FormEventPrices/FormEventPrices";
import FormEventRegister from "../../components/FormEventRegister/FormEventRegister";
import Map from "../../components/Map/Map";
import { useParams, useSearchParams } from "react-router-dom";
import Box from "@mui/material/Box";
import Grid from "@mui/material/Grid";
import { datetimeToLongString } from "../../utils/datetime";
import { compareEventSignup } from "../../utils/sort";
import { ROUTES } from "../../routes";
import IconEast from "@mui/icons-material/East";
import Alert from "@mui/material/Alert";

const BACKEND_BASE_URL = new URL(process.env.REACT_APP_ORG_API_URL).origin;
const TOWERS_BASE_URL = new URL(process.env.REACT_APP_TOWERS_BASE_URL).origin;

function CalendarEventPage() {
  const [t, i18n] = useTranslation("common");
  const { year, month, day, code, token } = useParams();

  const [searchParams] = useSearchParams();
  const entityToken = searchParams.get("entityToken");
  const registrationStatus = searchParams.get("registrationStatus");

  const [event, setEvent] = React.useState(undefined);
  const [membership, setMembership] = React.useState(undefined);
  const [family, setFamily] = React.useState(undefined);
  const [entity, setEntity] = React.useState(undefined);

  const { user } = useAppContext();

  const theme = useTheme();
  const eventMatchesSm = useMediaQuery(theme.breakpoints.up("sm"));

  React.useEffect(() => {
    if (user) {
      setFamily(user.family);
    } else if (entityToken !== undefined) {
      apiUserFamily(entityToken).then((response) => {
        if (response.status === 200) {
          setFamily(response.data);
        }
      });
    }
  }, [user, setFamily, entityToken]);

  React.useEffect(() => {
    if (user) {
      setEntity(user.entity);
    } else if (entityToken !== undefined) {
      apiPaymentEntityMe(entityToken).then((response) => {
        if (response.status === 200) {
          setEntity(response.data);
        }
      });
    }
  }, [user, setEntity, entityToken]);

  React.useEffect(() => {
    if (token) {
      apiEventPage(undefined, undefined, token, entityToken).then(
        (response) => {
          if (response.status === 200) {
            const currentEvent = response.data;

            if (currentEvent.module === Module.TOWERS) {
              window.location.href =
                TOWERS_BASE_URL +
                ROUTES["calendar-event-signup"].path.replace(":token", token);
            }

            setEvent(currentEvent);
          }
        },
      );
    } else {
      const date = new Date(year + "-" + month + "-" + day);
      apiEventPage(
        date.toISOString().substring(0, 10),
        code,
        undefined,
        entityToken,
      ).then((response) => {
        if (response.status === 200) {
          const currentEvent = response.data;

          if (currentEvent.module === Module.TOWERS) {
            window.location.href =
              TOWERS_BASE_URL +
              ROUTES["calendar-event"].path
                .replace(":year", year)
                .replace(":month", month)
                .replace(":day", day)
                .replace(":code", code);
          }

          setEvent(currentEvent);
        }
      });
    }
  }, [
    setEvent,
    year,
    month,
    day,
    code,
    token,
    entityToken,
    i18n.resolvedLanguage,
  ]);

  React.useEffect(() => {
    if (user) {
      apiMembershipList().then((response) => {
        if (response.status === 200) {
          const currentMembership = response.data.results.find(
            (membership: any) => {
              return membership.is_active;
            },
          );
          setMembership(currentMembership);
        }
      });
    }
  }, [user, i18n.resolvedLanguage, setMembership, t]);

  const userMembershipModules =
    membership &&
    membership.modules.map((membershipModule: any) => membershipModule.module);
  const eventSignup =
    event &&
    event.signups
      .sort(compareEventSignup)
      .find(
        (eventSignup: any) =>
          !eventSignup.module ||
          (userMembershipModules &&
            userMembershipModules.includes(eventSignup.module)),
      );

  const eventSubtitle = event && (
    <>
      <Typography
        variant="h6"
        fontWeight={700}
        align="center"
        color="white"
        mb={event.location ? 0 : 3}
      >
        {datetimeToLongString(i18n.resolvedLanguage, event.time_from)}
      </Typography>
      {event.location && (
        <Typography
          variant="h6"
          fontWeight={700}
          color="white"
          align="center"
          mb={0}
        >
          <Link
            color="white"
            underline="none"
            href={
              "http://google.com/maps/place/" +
              event.location.coordinate_lat +
              "," +
              event.location.coordinate_lon
            }
            target="_blank"
          >
            {event.location.name}
          </Link>
        </Typography>
      )}
    </>
  );

  const hasContentDescription =
    event &&
    !token &&
    (event.description ||
      (event.agenda_items && event.agenda_items.length > 0) ||
      (event.links && event.links.length > 0));
  const hasContentPrices =
    event &&
    !token &&
    event.prices &&
    event.prices.filter((eventPrice: any) => eventPrice.amount.amount > 0)
      .length > 0;
  const hasContentSignup =
    event && event.require_signup && event.require_approve;
  const hasContentPoster =
    event && !token && ((event.poster && event.poster.large) || event.location);

  const hasContent =
    event &&
    (hasContentDescription ||
      hasContentPrices ||
      hasContentSignup ||
      hasContentPoster);

  const content = (
    <>
      {hasContent ? (
        <Stack
          spacing={6}
          direction="column"
          className={styles.pressContainerBox}
        >
          {hasContentDescription && (
            <Stack spacing={3} direction="column">
              <Typography
                variant="body1"
                component="div"
                className={styles.calendarEventDescription}
              >
                <div
                  dangerouslySetInnerHTML={{
                    __html: markdown(event.description).toString(),
                  }}
                ></div>
              </Typography>
              {event.agenda_items && event.agenda_items.length > 0 && (
                <Box>
                  <Typography variant="h6" fontWeight={700} textAlign="center">
                    {t("pages.calendar-event.agenda.title")}
                  </Typography>

                  <List dense={true}>
                    {event.agenda_items.map((agendaItem: any) => (
                      <ListItem className={styles.calendarEventListItem}>
                        <ListItemText
                          primary={
                            <Typography
                              variant="body1"
                              fontWeight={700}
                              align="center"
                            >
                              {new Date(
                                agendaItem.time_from,
                              ).toLocaleTimeString(i18n.resolvedLanguage, {
                                hour12: false,
                                hour: "2-digit",
                                minute: "2-digit",
                              }) +
                                " — " +
                                agendaItem.name}
                            </Typography>
                          }
                          secondary={
                            <Typography
                              variant="body2"
                              component="div"
                              align="center"
                            >
                              <div
                                dangerouslySetInnerHTML={{
                                  __html: markdown(
                                    agendaItem.description,
                                  ).toString(),
                                }}
                              ></div>
                            </Typography>
                          }
                        />
                      </ListItem>
                    ))}
                  </List>
                </Box>
              )}
              {event.links && event.links.length > 0 && (
                <Box>
                  <Stack
                    direction={eventMatchesSm ? "row" : "column"}
                    spacing={eventMatchesSm ? 2 : 2}
                    justifyContent="center"
                  >
                    {event.links.map((eventLink: any) => {
                      return (
                        <Button
                          variant="contained"
                          type="submit"
                          disableElevation
                          href={eventLink.external_url}
                        >
                          {eventLink.title}
                          <IconEast className={styles.iconEast} />
                        </Button>
                      );
                    })}
                  </Stack>
                </Box>
              )}
            </Stack>
          )}

          {hasContentPrices && (
            <Box>
              <Box mb={3}>
                <Typography variant="h5" fontWeight="700" align="center" mb={1}>
                  {t("pages.calendar-event.register.prices.title")}
                </Typography>
                <Typography variant="body1" align="center">
                  {t("pages.calendar-event.register.prices.description")}
                </Typography>
              </Box>
              <FormEventPrices event={event} />
            </Box>
          )}

          {hasContentSignup && (
            <Box>
              <Box mb={3}>
                <Typography variant="h5" fontWeight="700" align="center">
                  {t("pages.calendar-event.register")}
                </Typography>
                {event.has_token && (
                  <Grid container spacing={3} justifyContent="center">
                    <Grid size={{ xs: 12, sm: 10, md: 7, lg: 10, xl: 8 }}>
                      <Alert severity="warning" className={styles.alert}>
                        {t("pages.calendar-event.register.description-token")}
                      </Alert>
                    </Grid>
                  </Grid>
                )}
              </Box>
              {eventSignup ? (
                eventSignup.is_open ? (
                  <FormEventRegister
                    event={event}
                    family={family}
                    entity={entity}
                    entityToken={entityToken}
                    registrationStatus={registrationStatus}
                  />
                ) : (
                  <>
                    <Typography variant="body1" align="center" mb={1}>
                      {eventSignup.is_full
                        ? t("pages.calendar-event.register-closed-full")
                        : eventSignup.time_from && eventSignup.time_to
                          ? t("pages.calendar-event.register-opening-dates-1") +
                            " " +
                            datetimeToLongString(
                              i18n.resolvedLanguage,
                              new Date(eventSignup.time_from),
                            ) +
                            " " +
                            t("pages.calendar-event.register-opening-dates-2") +
                            " " +
                            datetimeToLongString(
                              i18n.resolvedLanguage,
                              new Date(eventSignup.time_to),
                            ) +
                            "."
                          : eventSignup.time_from
                            ? t(
                                "pages.calendar-event.register-opening-future-1",
                              ) +
                              " " +
                              datetimeToLongString(
                                i18n.resolvedLanguage,
                                new Date(eventSignup.time_from),
                              ) +
                              "."
                            : eventSignup.time_to
                              ? t(
                                  "pages.calendar-event.register-opening-past-1",
                                ) +
                                " " +
                                datetimeToLongString(
                                  i18n.resolvedLanguage,
                                  new Date(eventSignup.time_to),
                                ) +
                                "."
                              : t("pages.calendar-event.register-closed")}{" "}
                      {!eventSignup.is_full &&
                        t("pages.calendar-event.register-opening-login")}
                    </Typography>
                    <Typography variant="body1" align="center">
                      <Link
                        color="secondary"
                        underline="none"
                        href={
                          eventSignup.is_full
                            ? ROUTES["about-contact"].path
                            : user
                              ? ROUTES.membership.path
                              : ROUTES["user-login"].path
                        }
                        className={styles.link}
                      >
                        {eventSignup.is_full
                          ? t(
                              "pages.calendar-event.register-opening-login.text-contact",
                            )
                          : user
                            ? t(
                                "pages.calendar-event.register-opening-login.text-login-membership",
                              )
                            : t(
                                "pages.activity-kids.content.section-register.text-login-link",
                              )}
                        <IconEast className={styles.iconEast} />
                      </Link>
                    </Typography>
                  </>
                )
              ) : (
                <Typography variant="body2" align="center">
                  {t("pages.calendar-event.register-closed")}
                </Typography>
              )}
            </Box>
          )}

          {hasContentPoster && (
            <Grid container spacing={{ xs: 3, md: 4 }} mt={6}>
              {event.poster && event.poster.large && (
                <Grid
                  size={{
                    xs: 12,
                    sm: 6,
                    md: 4,
                  }}
                >
                  <Link href={BACKEND_BASE_URL + event.poster.large}>
                    <img
                      src={BACKEND_BASE_URL + event.poster.large}
                      className={styles.calendarEventPoster}
                      alt="poster"
                    />
                  </Link>
                </Grid>
              )}
              {event.location && (
                <Grid
                  size={{
                    xs: 12,
                    sm: event.poster && event.poster.large ? 6 : 12,
                    md: event.poster && event.poster.large ? 8 : 12,
                  }}
                >
                  {" "}
                  <Card
                    variant="outlined"
                    className={styles.mapCard}
                    sx={{
                      minHeight:
                        event.poster && event.poster.large
                          ? "400px"
                          : "500px !important",
                    }}
                  >
                    <Map
                      location={event.location}
                      coordinates={[
                        event.location.coordinate_lat,
                        event.location.coordinate_lon,
                      ]}
                      connections={event.location.connections}
                      eventType={event.type}
                      eventTheme={event.theme}
                    />
                  </Card>
                </Grid>
              )}
            </Grid>
          )}
        </Stack>
      ) : (
        <Typography
          variant="body1"
          component="div"
          className={styles.calendarEventDescription}
        >
          {t("pages.calendar-event.empty")}
        </Typography>
      )}
    </>
  );

  return event && event.picture && event.picture.medium ? (
    <PageImageHero
      title={event.title}
      description={eventSubtitle}
      content={content}
      loading={!event || !hasContent}
      hero={event.picture && BACKEND_BASE_URL + event.picture.medium}
      eventTheme={event.theme}
    />
  ) : (
    <PageBase
      title={event && event.title}
      description={eventSubtitle}
      content={content}
      loading={!event || !hasContent}
    />
  );
}

export default CalendarEventPage;
